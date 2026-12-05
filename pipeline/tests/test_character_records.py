"""str's character properties and unicodedata, compiled, against CPython at every code point (D2: RL-436, RL-438, RL-439).

The runtime reads one copy of str's records, CPython's own (`runtime/src/unicode.cpp`, a port of Objects/unicodectype.c over
`unicodetype_db.inc`), for the str methods, `_sre`, the number parsers and unicodedata's identifier and number properties; the
range tables generated beside them until 2026-12-05 are gone. unicodedata calls one primitive per operation, which converts its
argument as the clinic does, and the calling conventions' checks are the runtime's (`_cfunction_o`, `_cfunction_fastcall`).

The sweep asks, of each of the 1,114,112 code points, every str predicate and case mapping, what split, splitlines, strip, repr
and int make of it, `re`'s classes and case-insensitive set, `_sre`'s case functions and every unicodedata property in both
databases, and prints a CRC of each block of 4,096 answers: a difference names its property and its first block. The
second program compares the words of the conventions' and the conversions' errors, a type name of 60 bytes among them, which
CPython's %.50s cuts at a character's edge.

Run under pytest or directly: python3 -m pipeline.tests.test_character_records
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build
from pipeline.tests.test_compiled import same

_HAVE_CXX = shutil.which("g++") is not None

EVERY = r'''
import re
import sys
import unicodedata
import zlib

import _sre

STEP = 0x1000
CHUNKS = [[chr(c) for c in range(start, start + STEP)] for start in range(0, sys.maxunicode + 1, STEP)]
WORD, SPACE, DIGIT = re.compile(r"\w"), re.compile(r"\s"), re.compile(r"\d")
FOLDED = re.compile("(?i)[a-zà-ÿа-яἀ-῿Ⰰ-ⱟ\U00010400-\U0001044f]")
OLD = unicodedata.ucd_3_2_0


def show(label, f):
    sums = []
    for chunk in CHUNKS:
        text = "\x00".join([str(f(ch)) for ch in chunk])
        sums.append(f"{zlib.crc32(text.encode('utf-8', 'surrogatepass')):08x}")
    print(label + ":", " ".join(sums))


def show_text(label, f):                         # what a pattern makes of a whole block, one call a block
    print(label + ":", " ".join(f"{zlib.crc32(f(''.join(chunk)).encode('utf-8', 'surrogatepass')):08x}" for chunk in CHUNKS))


for label, f in (
        ("isalpha", str.isalpha), ("isdecimal", str.isdecimal), ("isdigit", str.isdigit), ("isnumeric", str.isnumeric),
        ("isalnum", str.isalnum), ("isspace", str.isspace), ("isprintable", str.isprintable), ("islower", str.islower),
        ("isupper", str.isupper), ("istitle", str.istitle), ("isidentifier", str.isidentifier), ("lower", str.lower),
        ("upper", str.upper), ("title", str.title), ("casefold", str.casefold), ("swapcase", str.swapcase),
        ("capitalize", str.capitalize), ("split", lambda ch: len(("a" + ch + "b").split())),
        ("splitlines", lambda ch: len(("a" + ch + "b").splitlines())), ("strip", lambda ch: len(ch.strip())), ("repr", repr),
        ("int", lambda ch: int(ch) if ch.isdecimal() else None), ("sre tolower", lambda ch: _sre.unicode_tolower(ord(ch))),
        ("sre iscased", lambda ch: _sre.unicode_iscased(ord(ch))),
        ("category", unicodedata.category), ("bidirectional", unicodedata.bidirectional), ("combining", unicodedata.combining),
        ("mirrored", unicodedata.mirrored), ("east_asian_width", unicodedata.east_asian_width),
        ("decomposition", unicodedata.decomposition), ("decimal", lambda ch: unicodedata.decimal(ch, None)),
        ("digit", lambda ch: unicodedata.digit(ch, None)), ("numeric", lambda ch: unicodedata.numeric(ch, None)),
        ("name", lambda ch: unicodedata.name(ch, None)), ("block", unicodedata.block),
        ("grapheme", unicodedata.grapheme_cluster_break), ("incb", unicodedata.indic_conjunct_break),
        ("pictographic", unicodedata.extended_pictographic), ("xidstart", unicodedata.isxidstart),
        ("xidcontinue", unicodedata.isxidcontinue),
        ("3.2 category", OLD.category), ("3.2 bidirectional", OLD.bidirectional), ("3.2 combining", OLD.combining),
        ("3.2 mirrored", OLD.mirrored), ("3.2 east_asian_width", OLD.east_asian_width), ("3.2 decomposition", OLD.decomposition),
        ("3.2 decimal", lambda ch: OLD.decimal(ch, None)), ("3.2 digit", lambda ch: OLD.digit(ch, None)),
        ("3.2 numeric", lambda ch: OLD.numeric(ch, None)), ("3.2 name", lambda ch: OLD.name(ch, None))):
    show(label, f)
for label, pattern in (("re word", WORD), ("re space", SPACE), ("re digit", DIGIT), ("re folded", FOLDED)):
    show_text(label, lambda text: pattern.sub("\x01", text))
'''

WORDS = '''
import cmath
import unicodedata

class Wide(str):
    pass

class Odd(str):
    def __len__(self):
        return 1

Long = type("\\u00c4" * 30, (), {})
U, OLD = unicodedata, unicodedata.ucd_3_2_0

def show(f, *args, **kwds):
    try:
        r = f(*args, **kwds)
        print(type(r).__name__, repr(r))
    except Exception as e:
        print(type(e).__name__, e)

CALLS = [((), {}), (("a", "b"), {}), (("a",), {"x": 1}), ((), {"chr": "a"}), ((1,), {}), ((None,), {}), ((Long(),), {}), (("",), {}),
         (("ab",), {}), ((Wide("\\u00e9"),), {}), ((Odd("ab"),), {}), (("\\u00e9",), {}), (("\\U0001f600",), {})]
for f in (U.category, U.bidirectional, U.combining, U.mirrored, U.east_asian_width, U.decomposition, U.block, U.grapheme_cluster_break,
          U.indic_conjunct_break, U.extended_pictographic, U.isxidstart, U.isxidcontinue, OLD.category, OLD.bidirectional, OLD.combining,
          OLD.mirrored, OLD.east_asian_width, OLD.decomposition, U.decimal, U.digit, U.numeric, U.name, OLD.decimal, OLD.digit,
          OLD.numeric, OLD.name):
    for args, kwds in CALLS + [(("a", "b", "c"), {}), (("x", 7), {}), (("5", 7), {})]:
        show(f, *args, **kwds)
for f in (U.normalize, U.is_normalized, OLD.normalize, OLD.is_normalized):
    for args in ((), ("NFC",), ("NFC", "a", "b"), (1, "a"), ("NFC", 1), (None, None), ("NFX", "a"), (Wide("NFD"), Wide("\\u00e9")),
                 ("NFC", Long()), (Long(), "a")):
        show(f, *args)
    show(f, "NFC", "a", x=1)
for f in (U.lookup, OLD.lookup):
    for args, kwds in ((), {}), (("A", "B"), {}), (("LATIN SMALL LETTER A",), {}), ((b"LATIN SMALL LETTER A",), {}), ((1,), {}), \\
                      ((Long(),), {}), (("x" * 300,), {}), (("A",), {"name": 1}):
        show(f, *args, **kwds)
for args, kwds in ((), {}), (("a", 1, 2, 3), {}), ((1,), {}), ((Long(),), {}), (("abc", "x"), {}), (("abc",), {"start": 1}):
    show(lambda *a, **k: list(map(str, U.iter_graphemes(*a, **k))), *args, **kwds)
for f in (cmath.acos, cmath.acosh, cmath.asin, cmath.asinh, cmath.atan, cmath.atanh, cmath.cos, cmath.cosh, cmath.exp, cmath.log10,
          cmath.sin, cmath.sinh, cmath.sqrt, cmath.tan, cmath.tanh, cmath.phase, cmath.polar, cmath.isfinite, cmath.isnan, cmath.isinf):
    for args, kwds in ((), {}), ((1, 2), {}), ((1,), {"x": 1}), (("x",), {}), ((0.5,), {}):
        show(f, *args, **kwds)
for args, kwds in ((), {}), ((1, 2, 3), {}), ((1,), {"base": 2}), ((8, 2), {}), (("x",), {}):
    show(cmath.log, *args, **kwds)
for args, kwds in ((), {}), ((1,), {}), ((1, 2, 3), {}), ((1, 2), {"x": 1}), ((1, 0.5), {}):
    show(cmath.rect, *args, **kwds)
'''


def test_every_code_point_as_cpython() -> None:
    if not _HAVE_CXX:
        return
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(EVERY, encoding="utf-8")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False, cwd=tmp, timeout=600)
        exe = build(prog, "prog.py")
        got = subprocess.run([str(exe)], capture_output=True, text=True, check=False, cwd=tmp, timeout=600)
    assert ref.returncode == 0 and ref.stdout, ref.stderr
    assert got.returncode == 0, got.stderr
    differs = []
    for mine, theirs in zip(got.stdout.splitlines(), ref.stdout.splitlines(), strict=True):
        if mine != theirs:
            label = theirs.partition(":")[0]
            block = next(i for i, (a, b) in enumerate(zip(mine.split()[-272:], theirs.split()[-272:], strict=True)) if a != b)
            differs.append(f"{label} from U+{block * 0x1000:04X}")
    assert not differs, differs


def test_the_conventions_and_conversions_words() -> None:
    if not _HAVE_CXX:
        return
    same(WORDS)


if __name__ == "__main__":
    test_every_code_point_as_cpython()
    test_the_conventions_and_conversions_words()
