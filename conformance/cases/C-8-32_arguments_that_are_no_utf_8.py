# clause: C-8-32
# spec: section 6 (str: surrogateescape at OS boundaries), section 8 (Environment) (D-21)
# status: P1
# source: Python/preconfig.c and Python/initconfig.c (the arguments decoded as Py_DecodeLocale decodes them: UTF-8 with
#         surrogateescape, D-15), Python/sysmodule.c (sys.argv, sys.orig_argv), Lib/os.py (fsencode, fsdecode)
"""A program's arguments are the operating system's bytes, decoded as a file's name is: UTF-8, and each byte that is no
UTF-8 as one lone surrogate (surrogateescape), so that `os.fsencode` gives the bytes back and a file named on the command
line is found whatever its name. The program starts itself again with arguments of each kind (plain, several bytes a
character, a sequence cut short, a byte that starts nothing, an encoded surrogate, a form too long, a code point past
the last) and prints what the second one saw: each argument's length, its code points, the bytes it encodes back to,
and whether the file it names is there with what was written to it."""
import os
import shutil
import sys
import tempfile

MARK = "--the-second-one"
GIVEN: tuple[bytes, ...] = (
    b"plain", "za\u017c\u00f3\u0142\u0107".encode(), b"\xf0\x9f\x98\x80", b"", b"two words",
    b"\xc3x.txt", b"\xff", b"a\x80b", b"\xe2\x82", b"\xe2\x82x", b"\xf0\x9f\x98", b"\xe9",
    b"\xed\xa0\x80", b"\xed\xb3\x83", b"\xc0\xaf", b"\xe0\x80\xaf", b"\xf4\x90\x80\x80", b"\xf8\x88\x80\x80\x80",
    b"x\xfe\xff y", b"\xc3\xa9\xc3", b"\xc3\xc3\xa9", b"=\x80=\xc2\x80=",
)
NAMES: tuple[bytes, ...] = (b"named plainly.txt", b"\xc3x.txt", b"caf\xe9.txt", "\u017c\u00f3\u0142w.txt".encode())


def second() -> None:
    """The program started again: what its arguments are."""
    at = sys.argv.index(MARK)
    rest, original = sys.argv[at + 1:], sys.orig_argv[sys.orig_argv.index(MARK) + 1:]
    print("    the same in sys.orig_argv:", rest == original, "| all of type str:", all(type(arg) is str for arg in sys.argv))
    if sys.argv[at - 1] == "files":
        for arg in rest:
            name = os.path.basename(arg)
            try:
                with open(arg, "rb") as f:
                    read = f.read()
            except OSError as exc:
                print("   ", ascii(name), type(exc).__name__)
            else:
                print("   ", ascii(name), "holds", read, "| its name's bytes are what it holds:", os.fsencode(name) == read)
        return
    for arg in rest:
        print("   ", len(arg), ascii(arg), os.fsencode(arg), arg.isprintable(), [hex(ord(c)) for c in arg if ord(c) > 127])


def again(kind: str, given: list[bytes]) -> None:
    """Start this program again with `given` after the mark, standard input at /dev/null and both outputs in one pipe."""
    here, there = os.pipe()
    argv = [os.fsencode(arg) for arg in sys.orig_argv] + [kind.encode(), MARK.encode(), *given]
    child = os.posix_spawn(sys.executable, argv, {"PYTHONHASHSEED": "0"},
                           file_actions=[(os.POSIX_SPAWN_OPEN, 0, "/dev/null", os.O_RDONLY, 0), (os.POSIX_SPAWN_DUP2, there, 1),
                                         (os.POSIX_SPAWN_DUP2, there, 2), (os.POSIX_SPAWN_CLOSE, here)])
    os.close(there)
    wrote = b""
    while chunk := os.read(here, 65536):
        wrote += chunk
    os.close(here)
    print(kind, len(given), "-> status", os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]))
    for line in wrote.decode().splitlines():
        print(line)


def main() -> None:
    again("arguments", list(GIVEN))
    again("one at a time", [GIVEN[5]])
    again("none", [])
    folder = tempfile.mkdtemp(prefix="c832-")
    try:
        paths: list[bytes] = []
        for name in NAMES:
            path = os.path.join(os.fsencode(folder), name)
            with open(path, "wb") as f:
                f.write(name)
            paths.append(path)
        paths.append(os.path.join(os.fsencode(folder), b"not \xff there"))
        again("files", paths)
    finally:
        shutil.rmtree(folder)


if MARK in sys.argv:
    second()
else:
    main()
