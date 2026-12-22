"""The codecs past the first ten (the escape codecs, C-7-109; the character-map codecs and the library's tables, C-7-110; UTF-7,
C-7-111; the ones the library writes in Python, C-7-112), compiled, against CPython: the messages the cases do not compare, the
type of an encoding map, and generated sweeps of each decoder and encoder (inputs from a fixed sequence, so both runs see the
same ones)."""
from __future__ import annotations

from pipeline.tests.test_review_2026_11_03 import same

SHOW = r'''
import codecs
import warnings
state = 20261222
def pick(n):
    global state
    state = (state * 1103515245 + 12345) % 2147483648
    return (state >> 8) % n
def show(f):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            print(ascii(f()), end="")
        except BaseException as e:
            print(type(e).__name__, ascii(str(e)), end="")
    print("", [(w.category.__name__, ascii(str(w.message))) for w in caught])
'''

ESCAPE_MESSAGES = SHOW + r'''
for f in (lambda: codecs.unicode_escape_decode(), lambda: codecs.unicode_escape_decode(5), lambda: codecs.unicode_escape_decode(b"a", 5),
          lambda: codecs.unicode_escape_decode(b"a", "strict", True, 1), lambda: codecs.unicode_escape_decode(b"a", "a\0b"), lambda: codecs.unicode_escape_decode(data=b"a"),
          lambda: codecs.unicode_escape_decode("\udc80"), lambda: codecs.unicode_escape_decode("\u0142"), lambda: codecs.unicode_escape_decode(b"\\x4"),
          lambda: codecs.unicode_escape_decode(b"\\N{NOPE}"), lambda: codecs.unicode_escape_decode(b"\\U00110000"), lambda: codecs.unicode_escape_decode(b"\\"),
          lambda: codecs.unicode_escape_decode(b"\\N{"), lambda: codecs.unicode_escape_decode(b"\\x4", "nope"), lambda: codecs.unicode_escape_decode(b"\\x4", "xmlcharrefreplace"),
          lambda: codecs.unicode_escape_decode(b"\\q\\400"), lambda: codecs.unicode_escape_decode(b"\\400\\q"), lambda: codecs.unicode_escape_decode(b"\\\xe9"),
          lambda: codecs.raw_unicode_escape_decode(), lambda: codecs.raw_unicode_escape_decode(5), lambda: codecs.raw_unicode_escape_decode(b"a", 5),
          lambda: codecs.raw_unicode_escape_decode(b"\\u12"), lambda: codecs.raw_unicode_escape_decode(b"\\U00110000"), lambda: codecs.raw_unicode_escape_decode(b"\\u12", "nope"),
          lambda: codecs.unicode_escape_encode(), lambda: codecs.unicode_escape_encode(b"a"), lambda: codecs.unicode_escape_encode("a", 5),
          lambda: codecs.unicode_escape_encode("a", "strict", 1), lambda: codecs.unicode_escape_encode("a", "a\0b"), lambda: codecs.unicode_escape_encode(str="a"),
          lambda: codecs.raw_unicode_escape_encode(), lambda: codecs.raw_unicode_escape_encode(5), lambda: codecs.raw_unicode_escape_encode("a", 5),
          lambda: codecs.escape_decode(), lambda: codecs.escape_decode(5), lambda: codecs.escape_decode(b"a", 5), lambda: codecs.escape_decode(b"a", "strict", 1),
          lambda: codecs.escape_decode(b"\\x4"), lambda: codecs.escape_decode(b"ab\\xg1"), lambda: codecs.escape_decode(b"\\"), lambda: codecs.escape_decode(b"\\x4", "nope"),
          lambda: codecs.escape_decode(b"\\x4", "n" * 500), lambda: codecs.escape_decode(b"\\x4", "\u0142" * 300), lambda: codecs.escape_decode(b"\\x4", "a\0b"),
          lambda: codecs.escape_decode("\udc80"), lambda: codecs.escape_decode(b"\\q\\400"), lambda: codecs.escape_decode(b"\\400\\q"), lambda: codecs.escape_decode(b"\\\xe9"),
          lambda: codecs.escape_encode(), lambda: codecs.escape_encode("a"), lambda: codecs.escape_encode(bytearray(b"a")), lambda: codecs.escape_encode(b"a", 5),
          lambda: codecs.escape_encode(b"a", "strict", 1), lambda: codecs.escape_encode(b"a", "a\0b"), lambda: codecs.escape_encode(data=b"a"),
          lambda: b"\\x4".decode("unicode_escape"), lambda: b"\\u12".decode("raw_unicode_escape"), lambda: b"\\x4".decode("unicode_escape", "nope"),
          lambda: "\u0142".encode("unicode_escape", "nope"), lambda: codecs.decode(b"\\x4", "unicode_escape"), lambda: codecs.encode("a", "unicode_escape", 5),
          lambda: [type(f).__name__ for f in (codecs.unicode_escape_decode, codecs.unicode_escape_encode, codecs.raw_unicode_escape_decode,
                                              codecs.raw_unicode_escape_encode, codecs.escape_decode, codecs.escape_encode)],
          lambda: [(f.__name__, f.__qualname__, f.__module__, f.__self__.__name__) for f in (codecs.unicode_escape_decode, codecs.escape_encode)],
          lambda: codecs.lookup("unicode_escape").name, lambda: codecs.lookup("raw-unicode-escape").name):
    show(f)
warnings.simplefilter("error")
for f in (lambda: b"\\q".decode("unicode_escape"), lambda: codecs.escape_decode(b"\\q"), lambda: b"\\400".decode("unicode_escape"), lambda: b"\\u0142".decode("unicode_escape")):
    try:
        print(ascii(f()))
    except BaseException as e:
        print(type(e).__name__, ascii(str(e)))
# reaches: DeprecationWarning '"\\q" is an invalid escape sequence
'''

ESCAPE_SWEEP = SHOW + r'''
PIECES = [b"\\", b"\\", b"\\", b"\\", b"x", b"u", b"U", b"N", b"{", b"}", b"0", b"1", b"7", b"8", b"9", b"a", b"f", b"F", b"g", b"n", b"t", b"\n", b"'", b'"',
          b"\xe9", b"\xff", b" ", b"LATIN SMALL LETTER A", b"4", b"1F600", b"00", b"d800", b"q", b"400", b"N{", b"\\x", b"\\u", b"\\U", b"\\N{", b"0001", b"0011"]
for turn in range(400):
    data = b"".join(PIECES[pick(len(PIECES))] for _ in range(1 + pick(9)))
    cut = pick(len(data) + 1)
    print(turn, data)
    for codec in ("unicode_escape", "raw_unicode_escape"):
        function = getattr(codecs, codec + "_decode")
        for errors in ("strict", "replace", "ignore", "backslashreplace", "surrogateescape"):
            show(lambda: function(data, errors))
            show(lambda: function(data, errors, False))
        def pieces():
            decoder = codecs.getincrementaldecoder(codec)("replace")
            return [decoder.decode(data[:cut]), decoder.decode(data[cut:]), decoder.getstate(), decoder.decode(b"", True)]
        show(pieces)
    for errors in (None, "replace", "ignore"):
        show(lambda: codecs.escape_decode(data, errors))
    show(lambda: codecs.escape_encode(data))
    show(lambda: codecs.escape_decode(codecs.escape_encode(data)[0])[0] == data)
CHARACTERS = ["a", "\\", "\n", "\t", "\r", "'", '"', "\x00", "\x1f", "\x7f", "\x80", "\xe9", "\xff", "\u0100", "\u0142", "\ud800", "\udfff", "\uffff", "\U00010000",
              "\U0001f600", "\U0010ffff", " ", "~"]
for turn in range(300):
    text = "".join(CHARACTERS[pick(len(CHARACTERS))] for _ in range(pick(7)))
    for codec in ("unicode_escape", "raw_unicode_escape"):
        show(lambda: (text.encode(codec), getattr(codecs, codec + "_encode")(text), text.encode(codec).decode(codec) == text))
# reaches: 399 b
'''

CHARMAP_MESSAGES = SHOW + r'''
import copy
import sys
made = codecs.charmap_build("\x00ab\u0142")
kind = type(made)
class Sub(str): pass
class Odd:
    def __getitem__(self, key): return [key]
class Named(dict): pass
for f in (lambda: codecs.charmap_build(), lambda: codecs.charmap_build(5), lambda: codecs.charmap_build(""), lambda: codecs.charmap_build("a", "b"),
          lambda: codecs.charmap_build(map="a"), lambda: codecs.charmap_build(b"a"), lambda: kind(), lambda: type("M", (kind,), {}), lambda: made.size(1),
          lambda: made.size(a=1), lambda: made.size(), lambda: kind.size(made), lambda: kind.size(5), lambda: kind.size(), lambda: made.x, lambda: setattr(made, "x", 1),
          lambda: sorted(set(dir(made)) - set(dir(object()))), lambda: sorted(vars(kind)), lambda: (kind.__name__, kind.__qualname__, kind.__module__, kind.__doc__),
          lambda: (kind.__flags__, kind.__basicsize__, kind.__itemsize__, kind.__mro__, kind.__bases__, kind.__dictoffset__, kind.__weakrefoffset__),
          lambda: (type(kind.size).__name__, kind.size.__doc__, kind.size.__name__, kind.size.__qualname__, kind.size.__objclass__ is kind),
          lambda: (hash(made) == hash(made), made == made, made != made, made == codecs.charmap_build("\x00ab\u0142"), bool(made)), lambda: repr(made)[:23],
          lambda: copy.copy(made), lambda: copy.deepcopy(made), lambda: made.__reduce_ex__(2), lambda: made.__reduce__(), lambda: made.__dict__, lambda: vars(made),
          lambda: made.__slots__, lambda: len(made), lambda: made[97], lambda: 97 in made, lambda: iter(made), lambda: sys.getsizeof(made), lambda: made.__sizeof__(),
          lambda: isinstance(made, object), lambda: type(codecs.charmap_build("ab")), lambda: codecs.charmap_build(Sub("\x00ab")).size(),
          lambda: codecs.charmap_decode(), lambda: codecs.charmap_decode("a"), lambda: codecs.charmap_decode(b"a", 5), lambda: codecs.charmap_decode(b"a", "strict", "", 1),
          lambda: codecs.charmap_decode(b"a", "a\0b", "x"), lambda: codecs.charmap_decode(data=b"a"), lambda: codecs.charmap_decode(b"a", "strict", 5),
          lambda: codecs.charmap_decode(b"a", "strict", {97: -1}), lambda: codecs.charmap_decode(b"a", "strict", {97: 0x110000}), lambda: codecs.charmap_decode(b"a", "strict", {97: 2**70}),
          lambda: codecs.charmap_decode(b"a", "strict", {97: b"x"}), lambda: codecs.charmap_decode(b"a", "strict", {97: 1.5}), lambda: codecs.charmap_decode(b"a", "strict", Odd()),
          lambda: codecs.charmap_decode(b"a", "strict", {}), lambda: codecs.charmap_decode(b"ab", "strict", "x"), lambda: codecs.charmap_decode(b"a", "nope", {}),
          lambda: codecs.charmap_decode(b"a", "xmlcharrefreplace", {}), lambda: codecs.charmap_decode(b"a", "strict", made), lambda: codecs.charmap_decode(b"\x00\x01", "strict", Sub("xy")),
          lambda: codecs.charmap_encode(), lambda: codecs.charmap_encode(b"a"), lambda: codecs.charmap_encode("a", 5), lambda: codecs.charmap_encode("a", "strict", {}, 1),
          lambda: codecs.charmap_encode("a", "a\0b", {}), lambda: codecs.charmap_encode(str="a"), lambda: codecs.charmap_encode("a", "strict", 5),
          lambda: codecs.charmap_encode("a", "strict", {97: 256}), lambda: codecs.charmap_encode("a", "strict", {97: -1}), lambda: codecs.charmap_encode("a", "strict", {97: 2**70}),
          lambda: codecs.charmap_encode("a", "strict", {97: "x"}), lambda: codecs.charmap_encode("a", "strict", {97: 1.5}), lambda: codecs.charmap_encode("a", "strict", {97: bytearray(b"x")}),
          lambda: codecs.charmap_encode("a", "strict", {97: Named()}), lambda: codecs.charmap_encode("a", "strict", Odd()), lambda: codecs.charmap_encode("a", "strict", {}),
          lambda: codecs.charmap_encode("ab\u0142c", "strict", made), lambda: codecs.charmap_encode("a", "nope", {}), lambda: codecs.charmap_encode("c", "replace", made),
          lambda: codecs.charmap_encode("c", "xmlcharrefreplace", made), lambda: codecs.charmap_encode("\udc80c", "surrogateescape", made),
          lambda: "\u4e00".encode("cp1250"), lambda: b"\x81".decode("cp1252"), lambda: "\u4e00".encode("cp437"), lambda: "\u4e00".encode("cp1250", "nope"),
          lambda: b"\x81".decode("cp1252", "nope"), lambda: codecs.lookup("cp1250").name, lambda: codecs.lookup("windows-1252").name, lambda: codecs.lookup("cp9999"),
          lambda: [type(f).__name__ for f in (codecs.charmap_build, codecs.charmap_decode, codecs.charmap_encode)]):
    show(f)
# reaches: 'cannot create \'EncodingMap\' instances'
'''

CHARMAP_SWEEP = SHOW + r'''
MARKS = ["\x00", "\x00", "a", "b", "c", "?", "&", "#", ";", "1", "\\", "x", "\x7f", "\x80", "\xe9", "\u0100", "\u0142", "\u07ff", "\u0800", "\u4e00", "\ufffe", "\uffff",
         "\U00010000", "\ud800"]
VALUES = [None, 0, 65, 255, 256, -1, 0xfffe, 0x10ffff, 0x110000, True, "", "A", "\ufffe", "long", b"", b"B", b"two", 1.5]
class Lookup:
    def __init__(self, rows): self.rows, self.asked = rows, []
    def __getitem__(self, key):
        self.asked.append(key)
        return self.rows[key]
HANDLERS = ("strict", "ignore", "replace", "backslashreplace", "xmlcharrefreplace", "namereplace", "surrogateescape", "surrogatepass", "nope")
for turn in range(250):
    table = "".join(MARKS[pick(len(MARKS))] for _ in range(1 + pick(12)))
    if pick(4) == 0:
        table = "\x00" + table
    text = "".join(MARKS[pick(len(MARKS))] for _ in range(pick(8)))
    data = bytes(pick(14) for _ in range(pick(8)))
    print(turn, ascii(table), ascii(text), data)
    def built():
        made = codecs.charmap_build(table)
        return made.size() if type(made) is not dict else sorted(made.items())
    show(built)
    for errors in HANDLERS:
        show(lambda: codecs.charmap_encode(text, errors, codecs.charmap_build(table)))
        show(lambda: codecs.charmap_decode(data, errors, table))
    rows = {pick(14): VALUES[pick(len(VALUES))] for _ in range(pick(10))}
    rows.update({ord(MARKS[pick(len(MARKS))]): VALUES[pick(len(VALUES))] for _ in range(pick(10))})
    print(turn, ascii(rows))
    for errors in HANDLERS:
        show(lambda: codecs.charmap_encode(text, errors, rows))
        show(lambda: codecs.charmap_decode(data, errors, rows))
    lookup = Lookup(rows)
    show(lambda: (codecs.charmap_encode(text, ("ignore", "replace", "backslashreplace")[turn % 3], lookup), lookup.asked))
    lookup = Lookup(rows)
    show(lambda: (codecs.charmap_decode(data, ("ignore", "replace", "backslashreplace")[turn % 3], lookup), lookup.asked))
# reaches: 249 '
'''

TABLES = r'''
import codecs
import encodings.aliases
HAVE = """ascii latin_1 utf_8 utf_8_sig utf_16 utf_16_be utf_16_le utf_32 utf_32_be utf_32_le unicode_escape raw_unicode_escape charmap
cp037 cp1006 cp1026 cp1125 cp1140 cp1250 cp1251 cp1252 cp1253 cp1254 cp1255 cp1256 cp1257 cp1258 cp273 cp424 cp437 cp500 cp720 cp737 cp775 cp850
cp852 cp855 cp856 cp857 cp858 cp860 cp861 cp862 cp863 cp864 cp865 cp866 cp869 cp874 cp875 hp_roman8 iso8859_1 iso8859_10 iso8859_11 iso8859_13 iso8859_14
iso8859_15 iso8859_16 iso8859_2 iso8859_3 iso8859_4 iso8859_5 iso8859_6 iso8859_7 iso8859_8 iso8859_9 koi8_r koi8_t koi8_u kz1048 mac_arabic mac_croatian
mac_cyrillic mac_farsi mac_greek mac_iceland mac_latin2 mac_roman mac_romanian mac_turkish palmos ptcp154 tis_620""".split()
everything = bytes(range(256))
text = "".join(chr(c) for c in range(0x20, 0x2600, 7))
for name in HAVE:
    info = codecs.lookup(name)
    try:
        print(name, info.name, ascii(everything.decode(name, "replace")), text.encode(name, "replace"), text.encode(name, "xmlcharrefreplace")[:60],
              everything.decode(name, "ignore").encode(name) == bytes(b for b in everything if everything[b:b + 1].decode(name, "ignore")))
    except Exception as e:
        print(name, info.name, type(e).__name__, ascii(str(e)))
for alias, target in sorted(encodings.aliases.aliases.items()):
    if target in HAVE:
        print(alias, target, codecs.lookup(alias).name, codecs.lookup(alias) is codecs.lookup(target), codecs.lookup(alias.upper().replace("_", "-")).name)
# reaches: windows_1250 cp1250 cp1250
'''


UTF7_SWEEP = SHOW + r'''
for f in (lambda: codecs.utf_7_decode(), lambda: codecs.utf_7_decode("+AUI-"), lambda: codecs.utf_7_decode(b"a", 5), lambda: codecs.utf_7_decode(b"a", "strict", True, 1),
          lambda: codecs.utf_7_decode(b"a", "a\0b"), lambda: codecs.utf_7_decode(data=b"a"), lambda: codecs.utf_7_decode(b"+AUJ-"), lambda: codecs.utf_7_decode(b"+AUJ-", "nope"),
          lambda: codecs.utf_7_decode(b"+AUJ-", "xmlcharrefreplace"), lambda: codecs.utf_7_decode(b"\xff"), lambda: codecs.utf_7_decode(b"+!"), lambda: codecs.utf_7_decode(b"+2D0", None, True),
          lambda: codecs.utf_7_decode(b"+A-"), lambda: codecs.utf_7_decode(memoryview(b"+AUI-")), lambda: codecs.utf_7_decode(bytearray(b"+AUI")),
          lambda: codecs.utf_7_encode(), lambda: codecs.utf_7_encode(b"a"), lambda: codecs.utf_7_encode("a", 5), lambda: codecs.utf_7_encode("a", "strict", 1),
          lambda: codecs.utf_7_encode("a", "a\0b"), lambda: codecs.utf_7_encode(str="a"), lambda: codecs.utf_7_encode("\ud800", "nope"),
          lambda: b"+AUJ-".decode("utf-7"), lambda: b"\xff".decode("utf7", "nope"), lambda: "\u0142".encode("U7"), lambda: codecs.lookup("utf-7").name,
          lambda: [(f.__name__, f.__qualname__, f.__module__, type(f).__name__) for f in (codecs.utf_7_decode, codecs.utf_7_encode)]):
    show(f)
PIECES = [b"+", b"+", b"+", b"-", b"-", b"A", b"U", b"I", b"B", b"Q", b"g", b"2", b"D", b"3", b"e", b"0", b"/", b"a", b".", b" ", b"\n", b"\xff", b"\x80", b"!", b"~", b"\\",
          b"AUI", b"2D3eAA", b"2D0", b"3gA", b"AAA", b"//8", b"+-", b"+AUI-", b"="]
for turn in range(500):
    data = b"".join(PIECES[pick(len(PIECES))] for _ in range(1 + pick(9)))
    cut = pick(len(data) + 1)
    print(turn, data)
    for errors in ("strict", "replace", "ignore", "backslashreplace", "surrogateescape"):
        show(lambda: codecs.utf_7_decode(data, errors, True))
        show(lambda: codecs.utf_7_decode(data, errors, False))
    def pieces():
        decoder = codecs.getincrementaldecoder("utf-7")("replace")
        return [decoder.decode(data[:cut]), decoder.getstate(), decoder.decode(data[cut:]), decoder.getstate(), decoder.decode(b"", True)]
    show(pieces)
    def bytewise():
        decoder = codecs.getincrementaldecoder("utf-7")("ignore")
        return "".join(decoder.decode(data[i:i + 1]) for i in range(len(data))) + decoder.decode(b"", True)
    show(bytewise)
CHARACTERS = ["a", "Z", "0", "+", "-", "/", ".", " ", "\n", "\t", "~", "\\", "!", "\x00", "\x1f", "\x7f", "\x80", "\xe9", "\u0142", "\u65e5", "\ud800", "\udc00", "\udfff", "\uffff",
              "\U00010000", "\U0001f600", "\U0010ffff"]
for turn in range(400):
    text = "".join(CHARACTERS[pick(len(CHARACTERS))] for _ in range(pick(8)))
    show(lambda: (text.encode("utf-7"), codecs.utf_7_encode(text), text.encode("utf-7").decode("utf-7") == text))
    def parts():
        encoder = codecs.getincrementalencoder("utf-7")()
        return [encoder.encode(c) for c in text] + [encoder.encode("", True)]
    show(parts)
# reaches: 499 b
'''

PYTHON_CODECS = SHOW + r'''
LABELS = ["a", "b", "-", "xn--", "0", "\xe9", "\xfc", "\xdf", "\u0142", "\u0131", "\u03c2", "\u65e5", "\u0627", "\u05d0", "\xad", "\u200b", " ", "A", "\u212b", "\uff21", "\ud800",
          "\U0001f600", "\x00", "\x7f", "\u00a0", "\u2460", "\u3002", "."]
for turn in range(400):
    text = "".join(LABELS[pick(len(LABELS))] for _ in range(pick(10)))
    show(lambda: text.encode("punycode"))
    show(lambda: text.encode("punycode").decode("punycode") == text)
    show(lambda: codecs.encode(text, "rot13"))
    def pieces():
        encoder = codecs.getincrementalencoder("punycode")()
        return [encoder.encode(text[:3]), encoder.encode(text[3:]), encoder.encode("", True)]
    show(pieces)
PACKED = [b"a", b"-", b"xn--", b"bcher", b"kva", b"9", b"z", b"A", b".", b"\xff", b"0", b"wgv71a119e", b"80ak6aa92e", b"--", b"fa-hia", b"mgbh0fb"]
for turn in range(400):
    data = b"".join(PACKED[pick(len(PACKED))] for _ in range(pick(7)))
    for errors in ("strict", "ignore", "replace"):
        show(lambda: data.decode("punycode", errors))
    show(lambda: codecs.encode(data, "hex"))
    show(lambda: codecs.decode(data, "hex"))
    show(lambda: codecs.decode(codecs.encode(data, "zlib"), "zlib") == data)
    show(lambda: codecs.decode(data, "zlib"))
for f in (lambda: "a".encode("rot13"), lambda: b"a".decode("hex"), lambda: "a".encode("hex"), lambda: b"a".decode("zlib"), lambda: "a".encode("punycode", "nope"),
          lambda: codecs.encode("Hello", "rot13"), lambda: codecs.decode("Uryyb", "rot_13"), lambda: codecs.encode(b"abc", "hex"), lambda: codecs.decode(b"616263", "hex"),
          lambda: codecs.decode(b"6", "hex"), lambda: codecs.decode("616263", "hex"), lambda: codecs.encode("abc", "hex"), lambda: codecs.encode(5, "rot13"),
          lambda: codecs.decode(codecs.encode(b"abc" * 100, "zlib"), "zlib"), lambda: codecs.decode(b"abc", "zlib"), lambda: codecs.encode("abc", "zlib"),
          lambda: codecs.encode(b"abc", "hex", "ignore"), lambda: codecs.encode("a", "undefined"), lambda: codecs.decode(b"a", "undefined"), lambda: "a".encode("undefined"),
          lambda: [codecs.lookup(n).name for n in ("rot13", "hex", "zip", "zlib", "punycode", "undefined", "utf-7", "u7")], lambda: codecs.lookup("no-such"),
          lambda: [(codecs.lookup(n)._is_text_encoding, codecs.lookup(n).encode.__name__, codecs.lookup(n).incrementaldecoder.__name__) for n in ("rot13", "hex", "zlib", "punycode")],
          lambda: (codecs.getreader("rot13").__mro__[1].__name__, codecs.getincrementaldecoder("punycode").__mro__[1].__name__)):
    show(f)
# reaches: LookupError 'unknown encoding: no-such'
'''


def test_the_escape_codecs_messages() -> None:
    same(ESCAPE_MESSAGES)


def test_the_escape_codecs_over_generated_inputs() -> None:
    same(ESCAPE_SWEEP)


def test_the_character_map_codecs_messages_and_the_encoding_map() -> None:
    same(CHARMAP_MESSAGES)


def test_the_character_map_codecs_over_generated_tables_and_mappings() -> None:
    same(CHARMAP_SWEEP)


def test_every_table_of_the_library_and_each_name_it_is_found_by() -> None:
    same(TABLES)


def test_utf_7_messages_and_generated_inputs() -> None:
    same(UTF7_SWEEP)


def test_the_codecs_written_in_python_over_generated_inputs() -> None:
    same(PYTHON_CODECS)


if __name__ == "__main__":
    test_the_escape_codecs_messages()
    test_the_escape_codecs_over_generated_inputs()
    test_the_character_map_codecs_messages_and_the_encoding_map()
    test_the_character_map_codecs_over_generated_tables_and_mappings()
    test_every_table_of_the_library_and_each_name_it_is_found_by()
    test_utf_7_messages_and_generated_inputs()
    test_the_codecs_written_in_python_over_generated_inputs()
    print("ok")
