"""RL-1788 (the author's answer of 2026-12-29: repaired exactly): the text of the `locale` functions is CPython's under
every locale, not only under UTF-8 ones.

CPython decodes what the C library gives these functions by the current locale and strictly (`PyUnicode_DecodeLocale`), in
UTF-8 mode too, and for `localeconv` and `nl_langinfo` makes LC_CTYPE the locale of the text's own category while it
decodes. The runtime had decoded everything as UTF-8 with `surrogateescape`: under ISO-8859-15 the pound sign (the byte
0xA3) and the euro sign (0xA4) arrived as the lone surrogates `'\\udca3'` and `'\\udca4'`. Now `runtime/src/posix.cpp`
transcribes the C (`decode_locale`, `CtypeAs`).

* The rows: the currency symbol of `localeconv`, `nl_langinfo(CRNCYSTR)` and `locale.currency` under two ISO-8859-15
  locales and a UTF-8 one, each held to CPython's line as measured on 3.15.2 (2026-12-29).
* The sweep (locale_text/sweep.txt): every locale of a list as LC_CTYPE, alone and with each other one for the monetary,
  numeric, time, message and collation categories; in each state every field of `localeconv`, 25 items of `nl_langinfo`,
  the `gettext` family with text outside ASCII, the sign of `strcoll`, `locale.currency` and `locale.format_string`; and
  at the end arguments the C refuses and text that is no UTF-8. A locale the machine does not have is left out on both
  sides, so the comparison is whole wherever it runs (53,292 lines with the 39 locales of the development machine).

Run under pytest or directly: python3 -m pipeline.tests.test_locale_text
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("locale_text")
PROGRAM = '''import locale
import sys

try:
    locale.setlocale(locale.LC_ALL, sys.argv[1])
except locale.Error:
    print("not installed")
    raise SystemExit
symbol = locale.localeconv()["currency_symbol"]
print(ascii(symbol), ascii(locale.nl_langinfo(locale.CRNCYSTR)), ascii(locale.currency(1234.5, grouping=True)))
'''
# the locale and the line of both sides
ROWS = (
    ("en_GB.iso885915", r"'\xa3' '-\xa3' '\xa31,234.50'"),
    ("en_IE@euro", r"'\u20ac' '-\u20ac' '\u20ac1,234.50'"),
    ("en_GB.UTF-8", r"'\xa3' '-\xa3' '\xa31,234.50'"),
)
# glibc's names for the C locales and the English ones; the sweep leaves out what is not installed
NAMES = ("C", "C.utf8", "POSIX", "en_AG", "en_AU", "en_AU.utf8", "en_BW", "en_BW.utf8", "en_CA", "en_CA.utf8", "en_DK", "en_DK.utf8",
         "en_GB", "en_GB.iso885915", "en_GB.utf8", "en_HK", "en_HK.utf8", "en_IE", "en_IE@euro", "en_IE.utf8", "en_IL", "en_IN", "en_NG",
         "en_NZ", "en_NZ.utf8", "en_PH", "en_PH.utf8", "en_SC.utf8", "en_SE.utf8", "en_SG", "en_SG.utf8", "en_US", "en_US.iso885915",
         "en_US.utf8", "en_ZA", "en_ZA.utf8", "en_ZM", "en_ZW", "en_ZW.utf8")


@pytest.mark.parametrize("row", ROWS, ids=[row[0] for row in ROWS])
def test_a_currency_symbol_outside_ascii(tmp_path: Path, row: tuple[str, str]) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    name, line = row
    program = tmp_path / "prog.py"
    program.write_text(PROGRAM, encoding="utf-8")
    reference = run(sys.executable, "-P", "-s", str(program), name)
    if reference == (0, "not installed\n", ""):
        pytest.skip(f"the locale {name} is not installed")
    assert reference == (0, line + "\n", "")
    assert run(str(build(program, "prog.py", notes=False)), name) == reference


def test_the_sweep(tmp_path: Path) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    program = tmp_path / "prog.py"
    program.write_text("# mypy: ignore-errors\n" + (HERE / "sweep.txt").read_text(encoding="utf-8"), encoding="utf-8")
    names = ",".join(NAMES)
    reference = run(sys.executable, "-P", "-s", str(program), names)
    assert reference[0] == 0 and not reference[2], reference[2][-400:]
    lines = reference[1].splitlines()
    assert len(lines) > 100 and lines[-1].startswith("C gettext high "), lines[-1:]
    got = run(str(build(program, "prog.py", notes=False)), names)
    assert got[0] == 0 and not got[2], (got[0], got[2][-400:])
    theirs = got[1].splitlines()
    differing = [(a, b) for a, b in zip(lines, theirs, strict=False) if a != b]
    assert len(theirs) == len(lines) and not differing, (len(lines), len(theirs), differing[:4])


# A fresh process on both sides for each row. Set TZ before starting, load the unusual names only after importing time.
def _edges(folder: Path) -> tuple[Path, Path]:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    program = folder / "edges.py"
    shutil.copyfile(HERE / "edges.txt", program)
    return program, build(program, "edges.py", notes=False)


def _compare(program: Path, binary: Path, mode: str, setting: str, *args: str, preload: Path | None = None) -> bytes:
    env = dict(os.environ, PYTHONHASHSEED="0", TZ="UTC0", LANGUAGE="")
    env.pop("BELLA_TEST_LOCALE", None)
    if preload:
        env["LD_PRELOAD"] = str(preload)
    row = (mode, setting, *args)
    reference = subprocess.run([sys.executable, "-P", "-s", program, *row], env=env, capture_output=True, timeout=60)
    assert reference.returncode == 0 and not reference.stderr and reference.stdout, (row, reference.stderr)
    got = subprocess.run([binary, *row], env=env, capture_output=True, timeout=60)
    if args[-1:] == ("missing",):
        # A second object of a built-in module is E-04's (Question 54).
        assert b"set None\n" in reference.stdout
        assert got.returncode == 70 and b"a second module object of the built-in module 'time'" in got.stderr
    else:
        assert (got.returncode, got.stdout, got.stderr) == (0, reference.stdout, b""), row
    return reference.stdout


def _installed() -> list[str]:
    return subprocess.check_output(["locale", "-a"], text=True).splitlines() if shutil.which("locale") else []


def _settings() -> list[str]:
    installed = _installed()
    return ["C", "C.UTF-8", *(s for s in ("en_US", "en_GB.iso885915", "en_IE@euro", "ja_JP.eucjp", "ru_RU.koi8r") if s in installed)]


def test_locale_categories_and_callers(tmp_path: Path) -> None:
    pair = _edges(tmp_path)
    settings = _settings()
    for name in settings:
        for other in settings:
            if name != other:
                _compare(*pair, "categories", name, other)
        for mode in ("args", "formats", "errors"):
            _compare(*pair, mode, name)


def test_locale_catalog(tmp_path: Path) -> None:
    # C suppresses translation. Supply distinct one-message GNU catalogs for two categories of an installed locale.
    name = next((s for s in _installed() if s not in ("POSIX", "C") and not s.startswith("C.")), None)
    if name is None:
        pytest.skip("needs a locale with gettext translations")
    with tempfile.TemporaryDirectory() as folder:
        for category, domain, key, word in (("LC_TIME", "sample", b"word", b"time"), ("LC_MESSAGES", "sample", b"word", b"messages"),
                                            ("LC_MESSAGES", "libc", b"No such file or directory", b"replaced")):
            path = Path(folder) / name / category / (domain + ".mo")
            path.parent.mkdir(parents=True, exist_ok=True)
            index = struct.pack("<11I", 0x950412de, 0, 1, 28, 36, 0, 0, len(key), 44, len(word), 45 + len(key))
            path.write_bytes(index + key + b"\0" + word + b"\0")
        out = _compare(*_edges(tmp_path), "catalog", name, folder)
        assert b"'time'" in out and b"'messages'" in out and b"'replaced'" in out


def _zone(path: Path, standard: bytes, summer: bytes) -> None:
    # TZif v1. Surround the second of init_timezone's two samples with DST.
    year = (365 * 24 + 6) * 3600
    start = int(time.time()) // year * year
    names = standard + b"\0" + summer + b"\0"
    header = struct.pack(">4s16x6I", b"TZif", 0, 0, 0, 2, 2, len(names))
    transitions = struct.pack(">iiBB", start + year // 4, start + 3 * year // 4, 1, 0)
    types = struct.pack(">iBBiBB", 3600, 0, 0, 7200, 1, len(standard) + 1)
    path.write_bytes(header + transitions + types + names)


def test_locale_zones(tmp_path: Path) -> None:
    pair = _edges(tmp_path)
    zones = [(b"AAA", b"BBB"), (b"", b""), (b"\xff", b"abc"), (b"A\xa3Z", b"B\xa4Z"), (b"a\xc3\xa9", b"abc"),
             (b"abcdefgh\xc3\xa9", b"xyz"), (b"yes", b"\xe2\x82"), (b"x\xe2\x82q", b"\xff"), (b"\xf4\x90\x80\x80", b"x"),
             (b"\xed\xa0\x80", b"z"), (b"\xc3\xa9\xffz", b"y"), (b"ABCDEFGHIJKL", b"1234567890")]
    settings = _settings()
    with tempfile.TemporaryDirectory() as folder:
        for i, (standard, summer) in enumerate(zones):
            path = Path(folder) / f"zone{i}"
            _zone(path, standard, summer)
            for name in settings:
                for module in ("original", "module"):
                    _compare(*pair, "zone", name, str(path), module)
            if i == 0:
                for module in ("none", "object", "missing"):
                    _compare(*pair, "zone", "C", str(path), module)


def test_locale_libc_failures(tmp_path: Path) -> None:
    if sys.platform != "linux" or not shutil.which("gcc"):
        pytest.skip("needs LD_PRELOAD and gcc")
    lib = tmp_path / "libc_test.so"
    built = subprocess.run(["gcc", "-shared", "-fPIC", HERE / "libc.c", "-ldl", "-o", lib], capture_output=True)
    if built.returncode:
        pytest.skip(f"cannot build the libc fixture: {built.stderr!r}")
    pair = _edges(tmp_path)
    for name in _settings():
        for mode in ("query", "numeric", "bad", "switch", "restore", "strings", "msg", "interrupt", "wide", "gmtime"):
            out = _compare(*pair, mode, name, preload=lib)
            if mode == "wide":
                assert b"U+110000" in out and b"U+ffffffff" in out


if __name__ == "__main__":
    for one in ROWS:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                test_a_currency_symbol_outside_ascii(Path(tmp), one)
            except pytest.skip.Exception as skipped:
                print("skipped", one[0], skipped)
            else:
                print("ok", one[0])
    with tempfile.TemporaryDirectory() as tmp:
        test_the_sweep(Path(tmp))
    print("ok", test_the_sweep.__name__)

    for check in (test_locale_categories_and_callers, test_locale_catalog, test_locale_zones, test_locale_libc_failures):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                check(Path(tmp))
            except pytest.skip.Exception as skipped:
                print("skipped", check.__name__, skipped)
            else:
                print("ok", check.__name__)
