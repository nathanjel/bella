# clause: C-7-145
# spec: section 7
# status: P1
# source: dialect specification section 7, Modules/timemodule.c, Python/errors.c
"""The zone in a broken-down time follows LC_CTYPE. The published names use strict UTF-8 after the numeric fields."""
import locale
import os
import struct
import tempfile
import time


def zone(path: str, offset: int, name: bytes) -> None:
    # A TZif v1 file with a single type and no transitions, independent of the year of the two samples.
    with open(path, "wb") as file:
        file.write(struct.pack(">4s16x6IiBB", b"TZif", 0, 0, 0, 0, 1, len(name) + 1, offset, 0, 0) + name + b"\0")
    os.environ["TZ"] = ":" + path
    try:
        time.tzset()
    except UnicodeDecodeError as error:
        print("tzset", error.encoding, ascii(error.object), error.start, error.end)
    print(time.timezone, time.altzone, time.daylight, ascii(time.tzname))
    local = time.localtime(0)
    print("local", ascii(local.tm_zone), local.tm_gmtoff)
    try:
        print("format", ascii(time.strftime("%Z", local)))
    except UnicodeEncodeError as error:
        print("format", error.encoding, ascii(error.object), error.start, error.end)


with tempfile.TemporaryDirectory() as folder:
    for setting in ("C", "C.UTF-8"):
        print(locale.setlocale(locale.LC_ALL, setting))
        zone(os.path.join(folder, setting + ".valid"), 3600, b"a\xc3\xa9")
        time.daylight = 1  # make all three numeric writes observable on failure
        zone(os.path.join(folder, setting + ".bad"), 7200, b"x\xff")
        os.environ["TZ"] = "UTC0"
        time.tzset()
        print("width", len(time.strftime("abc%3000Yé%3000Y", time.gmtime(0))))
        try:
            os.stat(os.path.join(folder, "missing"))
        except OSError as exc:
            print(type(exc).__name__, exc.errno, exc.errno is not None and exc.strerror == os.strerror(exc.errno))
