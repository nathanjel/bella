"""datetime as CPython's C module, `_datetime`, in C++ (phase 2's B3, transcribed from Modules/_datetimemodule.c).

What a program sees of the module: its names and constants; timedelta's construction (keywords, floats and their rounding,
normalisation, the ranges), attributes, arithmetic with each operand type, comparisons, hash, repr and str; date's, time's and
datetime's construction and argument checks, the alternate constructors (fromtimestamp, fromordinal, fromisoformat,
fromisocalendar, combine, strptime), replace and copy.replace, the conversions (toordinal, weekday, isocalendar, timetuple,
utctimetuple, timestamp, ctime, isoformat and its timespec, strftime and __format__), arithmetic and comparisons between naive
and aware values and across zones, fold, hashes; tzinfo's abstract methods and fromutc, timezone's construction, names,
offsets, comparisons and pickling; subclasses (what each operation returns, a subclass's own methods); pickling and copying of
each type; and what each class and its methods are to introspection (type, the descriptors, signatures, docstrings).

No row prints a value that depends on the clock or the machine's time zone: now() and today() give their types alone, and
the timestamps are converted with an explicit zone.

Run under pytest or directly: python3 -m pipeline.tests.test_datetime_in_cpp
"""
from __future__ import annotations

from pipeline.tests.test_compiled import same

ROWS = r'''
import copy
import re
import sys
import warnings
import datetime as dt
from datetime import MAXYEAR, MINYEAR, UTC, date, datetime, time, timedelta, timezone, tzinfo


def masked(text):                                # an object's address
    return re.sub(r" at 0x[0-9a-f]+", "", text)


def show(label, f):
    try:
        print(label, "->", masked(repr(f())))
    except Exception as e:
        print(label, "->", type(e).__name__, masked(str(e)))


class Index:
    def __init__(self, v):
        self.v = v

    def __repr__(self):
        return "Index(%r)" % self.v

    def __index__(self):
        return self.v


class IntSub(int):
    pass


class FloatSub(float):
    pass


# ---- the module ----
print("names", sorted(n for n in dir(dt) if not n.startswith("_")))
print("constants", MINYEAR, MAXYEAR, UTC is timezone.utc, repr(UTC), dt.datetime_CAPI.__class__.__name__ if hasattr(dt, "datetime_CAPI") else None)
for cls in (date, datetime, time, timedelta, timezone, tzinfo):
    print("class", cls.__name__, cls.__module__, cls.__qualname__, [b.__name__ for b in cls.__mro__], cls.__flags__ & (1 << 10) != 0)

# ---- timedelta ----
for args, kw in (((), {}), ((1,), {}), ((1, 2, 3), {}), ((1, 2, 3, 4, 5, 6, 7), {}), ((), {"weeks": 1, "hours": 25}),
                 ((), {"days": -1}), ((), {"seconds": -1}), ((), {"microseconds": -1}), ((), {"days": 1.5}), ((), {"seconds": 0.5}),
                 ((), {"microseconds": 0.5}), ((), {"microseconds": 1.5}), ((), {"microseconds": 2.5}), ((), {"microseconds": -0.5}),
                 ((), {"milliseconds": 1.0005}), ((), {"days": 1e-6}), ((), {"hours": 1 / 3}), ((), {"weeks": 0.1, "days": 0.1, "hours": 0.1}),
                 ((), {"days": 999999999}), ((), {"days": 1000000000}), ((), {"days": -999999999}), ((), {"days": -1000000000}),
                 ((), {"seconds": 86400 * 999999999 + 86399}), ((), {"microseconds": 10**20}), ((), {"days": 1e10}), ((), {"days": float("nan")}),
                 ((), {"days": float("inf")}), ((), {"days": True}), ((), {"days": IntSub(3)}), ((), {"days": FloatSub(0.5)}),
                 ((), {"days": "1"}), ((), {"days": None}), ((), {"days": 1j}), ((), {"days": Index(2)}), ((), {"nope": 1}),
                 ((1, 2, 3, 4, 5, 6, 7, 8), {}), ((1,), {"days": 2}), ((), {"days": 2**64}), ((), {"seconds": 2**64}),
                 ((), {"microseconds": -(2**64)})):
    show("td " + repr(args) + " " + repr(kw), lambda: timedelta(*args, **kw))
td = timedelta(days=-1, seconds=5, microseconds=7)
print("td attrs", td.days, td.seconds, td.microseconds, td.total_seconds(), timedelta.min, timedelta.max, timedelta.resolution)
print("td str", str(td), str(timedelta(1)), str(timedelta(2, 3)), str(timedelta(microseconds=1)), str(timedelta(-2, 3, 4)), str(timedelta(0)))
print("td repr", repr(td), repr(timedelta()), repr(timedelta(seconds=1)), repr(timedelta(microseconds=-1)))
for label, f in (("+", lambda: td + timedelta(1)), ("-", lambda: td - timedelta(1)), ("neg", lambda: -td), ("pos", lambda: +td), ("abs", lambda: abs(td)),
                 ("* int", lambda: td * 3), ("int *", lambda: 3 * td), ("* float", lambda: timedelta(1) * 0.5), ("* float round", lambda: timedelta(microseconds=3) * 0.5),
                 ("* float round2", lambda: timedelta(microseconds=5) * 0.5), ("* nan", lambda: timedelta(1) * float("nan")), ("* inf", lambda: timedelta(1) * float("inf")),
                 ("* big", lambda: timedelta(1) * 10**10), ("* bool", lambda: timedelta(1) * True), ("/ int", lambda: timedelta(1) / 3), ("/ float", lambda: timedelta(1) / 2.5),
                 ("/ td", lambda: timedelta(1) / timedelta(hours=5)), ("/ 0", lambda: timedelta(1) / 0), ("/ td0", lambda: timedelta(1) / timedelta(0)),
                 ("/ 0.0", lambda: timedelta(1) / 0.0), ("// int", lambda: timedelta(1) // 7), ("// td", lambda: timedelta(1) // timedelta(hours=5)),
                 ("// 0", lambda: timedelta(1) // 0), ("// float", lambda: timedelta(1) // 2.0), ("%", lambda: timedelta(1) % timedelta(hours=5)),
                 ("% 0", lambda: timedelta(1) % timedelta(0)), ("divmod", lambda: divmod(timedelta(1), timedelta(hours=5))),
                 ("divmod neg", lambda: divmod(timedelta(-1), timedelta(hours=5))), ("divmod 0", lambda: divmod(timedelta(1), timedelta(0))),
                 ("max + 1", lambda: timedelta.max + timedelta.resolution), ("min - 1", lambda: timedelta.min - timedelta.resolution),
                 ("-min", lambda: -timedelta.min), ("abs min", lambda: abs(timedelta.min)), ("+ int", lambda: td + 1), ("- int", lambda: td - 1),
                 ("* str", lambda: td * "x"), ("/ str", lambda: td / "x"), ("// float td", lambda: td // 1.5), ("% int", lambda: td % 2),
                 ("bool", lambda: (bool(timedelta(0)), bool(td))), ("hash eq", lambda: hash(timedelta(1)) == hash(timedelta(hours=24))),
                 ("hash", lambda: hash(timedelta(1, 2, 3))), ("total_seconds big", lambda: timedelta.max.total_seconds())):
    show("td " + label, f)
for other in (timedelta(1), timedelta(0), 1, 1.0, None, "x", date(2020, 1, 1)):
    for name, op in (("==", lambda a, b: a == b), ("!=", lambda a, b: a != b), ("<", lambda a, b: a < b), ("<=", lambda a, b: a <= b),
                     (">", lambda a, b: a > b), (">=", lambda a, b: a >= b)):
        show("td " + name + " " + repr(other), lambda: op(timedelta(1), other))

# ---- date ----
for args, kw in (((2020, 1, 1), {}), ((1, 1, 1), {}), ((9999, 12, 31), {}), ((0, 1, 1), {}), ((10000, 1, 1), {}), ((2020, 0, 1), {}),
                 ((2020, 13, 1), {}), ((2020, 2, 30), {}), ((2021, 2, 29), {}), ((2020, 2, 29), {}), ((2020, 1, 0), {}), ((2020, 1, 32), {}),
                 ((), {"year": 2020, "month": 1, "day": 1}), ((2020,), {"month": 2, "day": 3}), ((2020, 1), {}), ((2020, 1, 1, 1), {}),
                 ((), {"year": 2020, "month": 1}), ((2020, 1, 1), {"year": 2}), ((2020, 1, 1), {"zz": 1}), ((2020.0, 1, 1), {}),
                 (("2020", 1, 1), {}), ((None, 1, 1), {}), ((True, 1, 1), {}), ((IntSub(2020), 1, 1), {}), ((Index(2020), 1, 1), {}),
                 ((2**31, 1, 1), {}), ((2**63, 1, 1), {}), ((-1, 1, 1), {}), ((2020, -1, 1), {}), ((2020, 1, -1), {}), ((b"\x07\xe4\x01\x01",), {}),
                 ((b"\x07\xe4\x0d\x01",), {}), ((b"\x07\xe4\x01",), {}), (("\x07\xe4\x01\x01",), {}), ((bytearray(b"\x07\xe4\x01\x01"),), {})):
    show("date " + repr(args) + " " + repr(kw), lambda: date(*args, **kw))
d = date(2020, 2, 29)
print("date attrs", d.year, d.month, d.day, date.min, date.max, date.resolution, d.toordinal(), d.weekday(), d.isoweekday())
ic = d.isocalendar()
print("isocalendar", ic, repr(ic), ic.year, ic.week, ic.weekday, tuple(ic), type(ic).__name__, type(ic).__module__, ic == (2020, 9, 6), ic[0])
show("isocalendar reduce", lambda: ic.__reduce__())
show("isocalendar deepcopy", lambda: copy.deepcopy(ic))
show("isocalendar new", lambda: type(ic)(2020, 1, 1))
show("isocalendar new kw", lambda: type(ic)(year=2020, week=1, weekday=1))
print("date str", str(d), repr(d), d.isoformat(), d.ctime(), format(d), format(d, "%Y/%m"), d.timetuple())
for value in (0, 1, -1, 1.5, 86400 * 365.25 * 30, 1e20, -1e20, float("nan"), "x", None, 2**70):
    show("date fromtimestamp " + repr(value), lambda: date.fromtimestamp(value).year if isinstance(value, (int, float)) and abs(value) < 1e15 and value == value else date.fromtimestamp(value))
for value in (1, 737850, 3652059, 0, 3652060, -1, 1.0, "1", True, Index(5), 2**70):
    show("date fromordinal " + repr(value), lambda: date.fromordinal(value))
for text in ("2020-02-29", "20200229", "2020-W09-6", "2020W096", "2020-02-30", "2020-13-01", "2020-1-1", "2020-02", "2020", "", " 2020-02-29",
             "2020-02-29 ", "2020-02-29T", "2020-02-29T00:00", "0000-01-01", "9999-12-31", "2020-W53-1", "2020-W54-1", "2020-W01-8", "2020-W00-1",
             "2020-02-29\x00", "２０２０-02-29", "2020/02/29"):
    show("date fromisoformat " + repr(text), lambda: date.fromisoformat(text))
for arg in (5, None, b"2020-01-01"):
    show("date fromisoformat " + repr(arg), lambda: date.fromisoformat(arg))
show("date fromisoformat kw", lambda: date.fromisoformat(date_string="2020-01-01"))
for args in ((2020, 1, 1), (2020, 53, 7), (2020, 54, 1), (2021, 53, 1), (2020, 0, 1), (2020, 1, 0), (2020, 1, 8), (0, 1, 1), (10000, 1, 1),
             ("2020", 1, 1), (2020.0, 1, 1), (2**70, 1, 1), (9999, 52, 6), (9999, 52, 5)):
    show("date fromisocalendar " + repr(args), lambda: date.fromisocalendar(*args))
show("date fromisocalendar kw", lambda: date.fromisocalendar(year=2020, week=1, day=1))
for kw in ({}, {"year": 2021}, {"month": 2, "day": 28}, {"day": 30}, {"year": 2021, "month": 2}, {"zz": 1}, {"year": "x"}, {"year": 1.0}, {"year": None}):
    show("date replace " + repr(kw), lambda: d.replace(**kw))
show("date replace pos", lambda: d.replace(2021))
show("date replace pos3", lambda: d.replace(2021, 3, 4))
show("date replace pos4", lambda: d.replace(2021, 3, 4, 5))
show("date copy.replace", lambda: copy.replace(d, day=1))
show("date copy.replace bad", lambda: copy.replace(d, hour=1))
for fmt in ("%Y-%m-%d", "%a %A %b %B %c %d %j %U %W %w %y %G %V %u", "%H:%M:%S %f %p", "%z|%Z|%:z", "%%", "%", "%Q", "", "%Y" * 100, "\x00%Y",
            "%-d", "%e", "é%Y€", "\udc80%Y"):
    show("date strftime " + repr(fmt), lambda: d.strftime(fmt))
for arg in (5, None, b"%Y"):
    show("date strftime " + repr(arg), lambda: d.strftime(arg))
show("date strftime kw", lambda: d.strftime(format="%Y"))
show("date format bad", lambda: format(d, 5))
show("date format kw", lambda: d.__format__(fmt="%Y"))
for label, f in (("+ td", lambda: d + timedelta(1)), ("td +", lambda: timedelta(1) + d), ("- td", lambda: d - timedelta(1)), ("- date", lambda: d - date(2020, 1, 1)),
                 ("+ td secs", lambda: d + timedelta(seconds=86399)), ("- td secs", lambda: d - timedelta(seconds=1)), ("max + 1", lambda: date.max + timedelta(1)),
                 ("min - 1", lambda: date.min - timedelta(1)), ("+ huge", lambda: d + timedelta.max), ("- datetime", lambda: d - datetime(2020, 1, 1)),
                 ("datetime -", lambda: datetime(2020, 1, 1) - d), ("+ int", lambda: d + 1), ("- int", lambda: d - 1), ("+ date", lambda: d + d),
                 ("hash eq", lambda: hash(d) == hash(date(2020, 2, 29))), ("hash", lambda: hash(date(2020, 1, 1))), ("bool", lambda: bool(date.min)),
                 ("sorted set", lambda: sorted({date(2020, 1, i) for i in range(1, 8)}) == [date(2020, 1, i) for i in range(1, 8)]),
                 ("set order", lambda: list({date(2020, 1, i): None for i in range(1, 6)})), ("weekday arg", lambda: d.weekday(1)),
                 ("toordinal arg", lambda: d.toordinal(1)), ("ctime arg", lambda: d.ctime(1)), ("isoformat arg", lambda: d.isoformat(1)),
                 ("timetuple arg", lambda: d.timetuple(1))):
    show("date " + label, f)
for other in (date(2020, 2, 29), date(2020, 3, 1), datetime(2020, 2, 29), 1, None, "x", time(1)):
    for name, op in (("==", lambda a, b: a == b), ("!=", lambda a, b: a != b), ("<", lambda a, b: a < b), (">=", lambda a, b: a >= b)):
        show("date " + name + " " + repr(other), lambda: op(d, other))
show("date today", lambda: type(date.today()).__name__)
show("date today arg", lambda: date.today(1))

# ---- tzinfo and timezone ----
class Base(tzinfo):
    pass


b = Base()
for name, f in (("utcoffset", lambda: b.utcoffset(None)), ("dst", lambda: b.dst(None)), ("tzname", lambda: b.tzname(None)),
                ("fromutc", lambda: b.fromutc(datetime(2020, 1, 1, tzinfo=b))), ("fromutc naive", lambda: b.fromutc(datetime(2020, 1, 1))),
                ("fromutc other", lambda: b.fromutc(datetime(2020, 1, 1, tzinfo=UTC))), ("fromutc int", lambda: b.fromutc(5)),
                ("utcoffset noarg", lambda: b.utcoffset()), ("reduce", lambda: b.__reduce__()), ("deepcopy", lambda: type(copy.deepcopy(b)).__name__),
                ("plain", lambda: tzinfo()), ("plain args", lambda: tzinfo(1)), ("plain utcoffset", lambda: tzinfo().utcoffset(None))):
    show("tzinfo " + name, f)


class Fixed(tzinfo):
    def __init__(self, minutes, name="F", dst=None):
        self.off = timedelta(minutes=minutes)
        self.name = name
        self.d = dst

    def utcoffset(self, when):
        return self.off

    def dst(self, when):
        return self.d

    def tzname(self, when):
        return self.name

    def __repr__(self):
        return "Fixed(%r)" % self.name


f60 = Fixed(60, "plus1", timedelta(0))
show("fromutc fixed", lambda: f60.fromutc(datetime(2020, 1, 1, tzinfo=f60)))
show("fromutc no dst", lambda: Fixed(60, "x", None).fromutc(datetime(2020, 1, 1, tzinfo=Fixed(60, "x", None))))
for args, kw in (((timedelta(0),), {}), ((timedelta(hours=5),), {}), ((timedelta(hours=-5, minutes=-30),), {}), ((timedelta(hours=5), "EST"), {}),
                 ((timedelta(hours=24),), {}), ((timedelta(hours=-24),), {}), ((timedelta(hours=23, minutes=59, seconds=59, microseconds=999999),), {}),
                 ((timedelta(seconds=1),), {}), ((timedelta(microseconds=1),), {}), ((5,), {}), ((None,), {}), ((timedelta(0), 5), {}),
                 ((timedelta(0), None), {}), ((), {"offset": timedelta(hours=1), "name": "x"}), ((), {}), ((timedelta(0), "a", 1), {}),
                 ((timedelta(0), "\udc80"), {})):
    show("timezone " + repr(args) + " " + repr(kw), lambda: timezone(*args, **kw))
tz5 = timezone(timedelta(hours=5, minutes=30), "IST")
print("timezone attrs", repr(timezone.utc), str(timezone.utc), repr(tz5), str(tz5), timezone.min, timezone.max, repr(timezone(timedelta(hours=-3))))
for label, f in (("utcoffset", lambda: tz5.utcoffset(None)), ("utcoffset dt", lambda: tz5.utcoffset(datetime(2020, 1, 1))), ("utcoffset int", lambda: tz5.utcoffset(5)),
                 ("dst", lambda: tz5.dst(None)), ("tzname", lambda: tz5.tzname(None)), ("tzname none", lambda: timezone(timedelta(hours=-3)).tzname(None)),
                 ("tzname seconds", lambda: timezone(timedelta(seconds=61)).tzname(None)), ("tzname micro", lambda: timezone(timedelta(microseconds=7)).tzname(None)),
                 ("tzname utc", lambda: timezone(timedelta(0)).tzname(None)), ("fromutc", lambda: tz5.fromutc(datetime(2020, 1, 1, tzinfo=tz5))),
                 ("fromutc naive", lambda: tz5.fromutc(datetime(2020, 1, 1))), ("fromutc other", lambda: tz5.fromutc(datetime(2020, 1, 1, tzinfo=UTC))),
                 ("fromutc int", lambda: tz5.fromutc(5)), ("eq", lambda: (timezone(timedelta(0)) == UTC, tz5 == timezone(tz5.utcoffset(None)), tz5 == 5)),
                 ("hash", lambda: hash(tz5) == hash(timezone(tz5.utcoffset(None)))), ("getinitargs", lambda: (tz5.__getinitargs__(), UTC.__getinitargs__())),
                 ("reduce", lambda: tz5.__reduce__()), ("reduce utc", lambda: UTC.__reduce__()), ("reduce_ex 2", lambda: tz5.__reduce_ex__(2)),
                 ("reduce_ex 0", lambda: UTC.__reduce_ex__(0)), ("copy", lambda: copy.copy(tz5) is tz5), ("deepcopy", lambda: copy.deepcopy(tz5) is tz5),
                 ("lt", lambda: UTC < tz5), ("subclass", lambda: type("Z", (timezone,), {}))):
    show("timezone " + label, f)

# ---- time ----
for args, kw in (((), {}), ((1, 2, 3, 4), {}), ((23, 59, 59, 999999), {}), ((24,), {}), ((0, 60), {}), ((0, 0, 60), {}), ((0, 0, 0, 1000000), {}),
                 ((-1,), {}), ((1,), {"tzinfo": UTC}), ((1,), {"tzinfo": 5}), ((1, 2, 3, 4, UTC), {}), ((1,), {"fold": 1}), ((1,), {"fold": 2}),
                 ((1,), {"fold": -1}), ((1,), {"fold": True}), ((1, 2, 3, 4, None, 1), {}), ((1,), {"zz": 1}), ((1.0,), {}), (("1",), {}),
                 ((Index(5),), {}), ((2**40,), {}), ((b"\x01\x02\x03\x00\x00\x04",), {}), ((b"\x01\x02\x03\x00\x00\x04", UTC), {}),
                 ((b"\x81\x02\x03\x00\x00\x04",), {}), ((b"\x18\x02\x03\x00\x00\x04",), {})):
    show("time " + repr(args) + " " + repr(kw), lambda: time(*args, **kw))
t = time(1, 2, 3, 4, tzinfo=f60)
print("time attrs", t.hour, t.minute, t.second, t.microsecond, t.tzinfo, t.fold, time.min, time.max, time.resolution)
print("time str", str(t), repr(t), repr(time(1, fold=1)), repr(time(1, 2, tzinfo=UTC, fold=1)), t.isoformat(), str(time()), format(t, "%H"))
for spec in ("auto", "hours", "minutes", "seconds", "milliseconds", "microseconds", "nope", "HOURS"):
    show("time isoformat " + spec, lambda: time(1, 2, 3, 456789).isoformat(spec))
    show("datetime isoformat " + spec, lambda: datetime(2020, 1, 2, 3, 4, 5, 6789).isoformat(timespec=spec))
show("time isoformat int", lambda: time(1).isoformat(5))
show("time isoformat kw", lambda: time(1).isoformat(timespec="hours"))
for label, f in (("utcoffset", lambda: t.utcoffset()), ("dst", lambda: t.dst()), ("tzname", lambda: t.tzname()), ("naive utcoffset", lambda: time(1).utcoffset()),
                 ("bad offset", lambda: time(1, tzinfo=Fixed(24 * 60)).utcoffset()), ("bad offset type", lambda: time(1, tzinfo=Fixed(0, "x", 5)).dst()),
                 ("tzname type", lambda: time(1, tzinfo=Fixed(0, 5)).tzname()), ("offset seconds", lambda: time(1, tzinfo=timezone(timedelta(seconds=30))).isoformat()),
                 ("offset micro", lambda: str(time(1, tzinfo=timezone(timedelta(microseconds=30))))), ("bool", lambda: (bool(time()), bool(time(tzinfo=f60)))),
                 ("hash naive", lambda: hash(time(1, 2)) == hash(time(1, 2, fold=1))), ("hash aware", lambda: hash(time(2, tzinfo=f60)) == hash(time(1, tzinfo=UTC))),
                 ("replace", lambda: t.replace(hour=5, tzinfo=None)), ("replace fold", lambda: t.replace(fold=1)), ("replace bad", lambda: t.replace(fold=3)),
                 ("replace pos", lambda: t.replace(5, 6)), ("copy.replace", lambda: copy.replace(t, minute=9)), ("fromisoformat", lambda: time.fromisoformat("01:02:03.004+01:00")),
                 ("strftime", lambda: t.strftime("%H %M %S %f %z %Z %:z %Y %d")), ("strftime naive", lambda: time(1).strftime("%z|%Z")),
                 ("+ td", lambda: t + timedelta(1)), ("- time", lambda: t - t)):
    show("time " + label, f)
for text in ("01:02", "01:02:03", "01:02:03.004", "01:02:03.004005", "01:02:03,004", "010203", "01", "1:02", "01:02:03.0045678", "01:02:03+05:00",
             "01:02:03Z", "01:02:03+0500", "01:02:03+05", "01:02:03-05:30:15.123", "24:00", "24:00:01", "25:00", "01:60", "", "T01:02", "01:02 ",
             "01:02:03+24:00", "01:02:03.1234567+00:00", "01:02:03.004+01:00:00.000001", "01:02:03\x00"):
    show("time fromisoformat " + repr(text), lambda: time.fromisoformat(text))
for other in (time(1, 2, 3, 4), time(0, 2, 3, 4, tzinfo=UTC), time(1), time(1, tzinfo=UTC), 1, None):
    for name, op in (("==", lambda a, b: a == b), ("<", lambda a, b: a < b)):
        show("time " + name + " " + repr(other), lambda: op(t, other))
        show("naive time " + name + " " + repr(other), lambda: op(time(1), other))

# ---- datetime ----
for args, kw in (((2020, 1, 2), {}), ((2020, 1, 2, 3, 4, 5, 6), {}), ((2020, 1, 2, 3, 4, 5, 6, UTC), {}), ((2020, 1, 2), {"tzinfo": UTC, "fold": 1}),
                 ((2020, 1, 2, 24), {}), ((2020, 1), {}), ((2020, 1, 2), {"fold": 2}), ((2020, 1, 2), {"tzinfo": 1}), ((), {}),
                 ((2020, 1, 2, 3, 4, 5, 6, UTC, 1), {}), ((2020, 1, 2, 3, 4, 5, 6, UTC, 1, 1), {}), ((2020.5, 1, 2), {}), ((2020, 1, 2, 1.0), {}),
                 ((b"\x07\xe4\x01\x02\x03\x04\x05\x00\x00\x06",), {}), ((b"\x07\xe4\x81\x02\x03\x04\x05\x00\x00\x06",), {}),
                 ((b"\x07\xe4\x01\x02\x03\x04\x05\x00\x00\x06", UTC), {}), ((b"\x07\xe4\x0d\x02\x03\x04\x05\x00\x00\x06",), {}),
                 ((2020, 1, 2), {"zz": 1}), ((2020, 1, 2, 3), {"hour": 3})):
    show("datetime " + repr(args) + " " + repr(kw), lambda: datetime(*args, **kw))
x = datetime(2020, 2, 29, 13, 14, 15, 161718, tzinfo=f60)
print("datetime attrs", x.year, x.month, x.day, x.hour, x.minute, x.second, x.microsecond, x.tzinfo, x.fold, datetime.min, datetime.max, datetime.resolution)
print("datetime str", str(x), repr(x), repr(datetime(2020, 1, 1, fold=1)), repr(datetime(2020, 1, 1, tzinfo=UTC, fold=1)), x.isoformat(), x.isoformat("_"),
      x.isoformat(sep="T"), x.ctime(), format(x, "%c"), x.date(), x.time(), x.timetz())
for label, f in (("isoformat sep int", lambda: x.isoformat(5)), ("isoformat sep long", lambda: x.isoformat("ab")), ("isoformat sep nul", lambda: x.isoformat("\x00")),
                 ("isoformat sep wide", lambda: x.isoformat("€")), ("timetuple", lambda: x.timetuple()), ("utctimetuple", lambda: x.utctimetuple()),
                 ("utctimetuple naive", lambda: datetime(2020, 1, 1).utctimetuple()), ("timetuple dst", lambda: datetime(2020, 1, 1, tzinfo=Fixed(0, "d", timedelta(hours=1))).timetuple()),
                 ("timetuple dst0", lambda: datetime(2020, 1, 1, tzinfo=Fixed(0, "d", timedelta(0))).timetuple().tm_isdst),
                 ("timestamp aware", lambda: x.timestamp()), ("timestamp utc", lambda: datetime(1970, 1, 1, tzinfo=UTC).timestamp()),
                 ("timestamp min", lambda: datetime.min.replace(tzinfo=UTC).timestamp()), ("toordinal", lambda: x.toordinal()),
                 ("utcoffset", lambda: x.utcoffset()), ("dst", lambda: x.dst()), ("tzname", lambda: x.tzname()), ("naive tzname", lambda: datetime(2020, 1, 1).tzname()),
                 ("astimezone utc", lambda: x.astimezone(UTC)), ("astimezone tz5", lambda: x.astimezone(tz5)), ("astimezone same", lambda: x.astimezone(f60) is x),
                 ("astimezone int", lambda: x.astimezone(5)), ("astimezone kw", lambda: x.astimezone(tz=UTC)), ("astimezone min", lambda: datetime.min.replace(tzinfo=f60).astimezone(UTC)),
                 ("astimezone max", lambda: datetime.max.replace(tzinfo=timezone(timedelta(hours=-1))).astimezone(UTC)),
                 ("astimezone none offset", lambda: datetime(2020, 1, 1, tzinfo=Fixed(0, "x")).astimezone(UTC)),
                 ("replace", lambda: x.replace(year=2021, tzinfo=None)), ("replace day", lambda: x.replace(day=30)), ("replace fold", lambda: x.replace(fold=1)),
                 ("replace pos", lambda: x.replace(2021, 3)), ("replace all", lambda: x.replace(2021, 3, 4, 5, 6, 7, 8, UTC, fold=1)),
                 ("copy.replace", lambda: copy.replace(x, second=0)), ("combine", lambda: datetime.combine(d, t)), ("combine tz", lambda: datetime.combine(d, t, UTC)),
                 ("combine tz none", lambda: datetime.combine(d, t, tzinfo=None)), ("combine kw", lambda: datetime.combine(date=d, time=t)),
                 ("combine bad", lambda: datetime.combine(t, d)), ("combine dt", lambda: datetime.combine(x, t)), ("combine fold", lambda: datetime.combine(d, time(1, fold=1)).fold),
                 ("strftime", lambda: x.strftime("%Y-%m-%dT%H:%M:%S.%f %z %Z %:z %j %U %G-W%V-%u %c %x %X %p")),
                 ("strftime naive z", lambda: datetime(2020, 1, 1).strftime("[%z][%Z][%:z]")),
                 ("strftime seconds offset", lambda: datetime(2020, 1, 1, tzinfo=timezone(timedelta(seconds=-61))).strftime("%z %:z")),
                 ("strftime micro offset", lambda: datetime(2020, 1, 1, tzinfo=timezone(timedelta(microseconds=61))).strftime("%z %:z")),
                 ("strftime year 5", lambda: datetime(5, 1, 1).strftime("%Y %G %y %C")), ("strftime tzname %", lambda: datetime(2020, 1, 1, tzinfo=Fixed(0, "a%Yb")).strftime("%Z")),
                 ("strftime tzname bad", lambda: datetime(2020, 1, 1, tzinfo=Fixed(0, 5)).strftime("%Z")), ("strftime long", lambda: len(x.strftime("%Y" * 2000))),
                 ("strptime", lambda: datetime.strptime("2020-02-29 13:14:15.161718 +0100", "%Y-%m-%d %H:%M:%S.%f %z")),
                 ("strptime naive", lambda: datetime.strptime("2020 59", "%Y %j")), ("strptime bad", lambda: datetime.strptime("2020", "%m")),
                 ("strptime kw", lambda: datetime.strptime(date_string="2020", format="%Y")), ("strptime int", lambda: datetime.strptime(5, "%Y")),
                 ("strptime fmt int", lambda: datetime.strptime("5", 5)), ("date strptime", lambda: date.strptime("2020-02-29", "%Y-%m-%d")),
                 ("date strptime time", lambda: date.strptime("2020 01", "%Y %H")), ("time strptime", lambda: time.strptime("13:14", "%H:%M")),
                 ("time strptime date", lambda: time.strptime("2020 13", "%Y %H")), ("time strptime tz", lambda: time.strptime("13 +0100", "%H %z")),
                 ("fromtimestamp utc", lambda: datetime.fromtimestamp(1e9, UTC)), ("fromtimestamp tz5", lambda: datetime.fromtimestamp(1e9, tz=tz5)),
                 ("fromtimestamp frac", lambda: datetime.fromtimestamp(1.5e9 + 0.0000005, UTC)), ("fromtimestamp neg", lambda: datetime.fromtimestamp(-1.5, UTC)),
                 ("fromtimestamp round", lambda: [datetime.fromtimestamp(v, UTC).microsecond for v in (0.0000015, 0.0000025, -0.0000015, 1.9999996)]),
                 ("fromtimestamp big", lambda: datetime.fromtimestamp(1e20, UTC)), ("fromtimestamp nan", lambda: datetime.fromtimestamp(float("nan"), UTC)),
                 ("fromtimestamp str", lambda: datetime.fromtimestamp("1", UTC)), ("fromtimestamp tz int", lambda: datetime.fromtimestamp(1, 5)),
                 ("fromtimestamp fixed", lambda: datetime.fromtimestamp(1e9, f60)), ("fromtimestamp naive type", lambda: type(datetime.fromtimestamp(1e9)).__name__),
                 ("now type", lambda: type(datetime.now()).__name__), ("now utc", lambda: datetime.now(UTC).tzinfo), ("now fixed", lambda: datetime.now(f60).tzinfo),
                 ("now int", lambda: datetime.now(5)), ("today type", lambda: type(datetime.today()).__name__), ("fromordinal", lambda: datetime.fromordinal(737850)),
                 ("fromisocalendar", lambda: datetime.fromisocalendar(2020, 9, 6))):
    show("datetime " + label, f)
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    show("utcnow type", lambda: type(datetime.utcnow()).__name__)
    show("utcfromtimestamp", lambda: datetime.utcfromtimestamp(1e9))
    show("utcfromtimestamp bad", lambda: datetime.utcfromtimestamp("x"))
print("warnings", [(w.category.__name__, str(w.message)) for w in caught])
for text in ("2020-02-29T13:14:15", "2020-02-29 13:14:15", "2020-02-29T13:14:15.161718+01:00", "2020-02-29T13:14:15Z", "2020-02-29", "2020-02-29T",
             "2020-02-29T13", "2020-02-29T1314", "20200229T131415", "2020-W09-6T13:14", "2020-02-29T13:14:15+01:00:00", "2020-02-29T13:14:15 +01:00",
             "2020-02-29T13:14:15\x00", "2020-02-29X13:14", "2020-02-29T24:00", "2020-02-29T24:00:00.000001", "2020-12-31T24:00", "9999-12-31T24:00",
             "2020-02-29T13:14:15.1234567", "2020-02-29T13:14:15,5", "2020-02-29T13:14:15+0100", "2020-02-29T13:14:15-0130", "2020-02-29T13:14:15+01",
             "2020-02-29T13:14:15+25:00", "2020-02-29T13:60", "2020-02-30T00:00", "", "2020-02-29T13:14:15.", "2020-02-29T13:14:15+", "2020-02-29T13:14:15Z+01:00",
             "2020-02-29T13:14:15.5Z", "2020-02-29T13:14:15.000000001+00:00"):
    show("datetime fromisoformat " + repr(text), lambda: datetime.fromisoformat(text))
for arg in (5, None, b"2020-01-01"):
    show("datetime fromisoformat " + repr(arg), lambda: datetime.fromisoformat(arg))
show("datetime fromisoformat kw", lambda: datetime.fromisoformat(date_string="2020-01-01"))
show("time fromisoformat kw", lambda: time.fromisoformat(time_string="01:02"))
for label, f in (("+ td", lambda: x + timedelta(1, 2, 3)), ("td +", lambda: timedelta(1) + x), ("- td", lambda: x - timedelta(seconds=1)),
                 ("- dt same tz", lambda: x - datetime(2020, 1, 1, tzinfo=f60)), ("- dt utc", lambda: x - datetime(2020, 1, 1, tzinfo=UTC)),
                 ("- naive aware", lambda: x - datetime(2020, 1, 1)), ("naive - aware", lambda: datetime(2020, 1, 1) - x),
                 ("- date", lambda: x - date(2020, 1, 1)), ("max + 1", lambda: datetime.max + timedelta.resolution), ("min - 1", lambda: datetime.min - timedelta.resolution),
                 ("+ int", lambda: x + 1), ("+ dt", lambda: x + x), ("bool", lambda: bool(datetime.min)), ("hash naive", lambda: hash(datetime(2020, 1, 1)) == hash(datetime(2020, 1, 1, fold=1))),
                 ("hash aware", lambda: hash(x) == hash(x.astimezone(UTC))), ("hash naive aware", lambda: hash(datetime(2020, 1, 1)) == hash(datetime(2020, 1, 1, tzinfo=UTC))),
                 ("hash tz error", lambda: hash(datetime(2020, 1, 1, tzinfo=Fixed(0, "x", None).__class__(24 * 60))))):
    show("datetime " + label, f)
for other in (x, x.astimezone(UTC), x.replace(tzinfo=None), datetime(2020, 1, 1), date(2020, 2, 29), 1, None, x.replace(fold=1)):
    for name, op in (("==", lambda a, b: a == b), ("!=", lambda a, b: a != b), ("<", lambda a, b: a < b), (">=", lambda a, b: a >= b)):
        show("datetime " + name + " " + repr(other), lambda: op(x, other))


class Gap(tzinfo):                                 # a zone whose offset depends on fold: the exception to interzone equality
    def utcoffset(self, when):
        return timedelta(hours=1 if when.fold else 0)

    def dst(self, when):
        return timedelta(0)


g0, g1 = datetime(2020, 1, 1, tzinfo=Gap()), datetime(2020, 1, 1, tzinfo=Gap(), fold=1)
print("fold eq", g0 == g1, g0 == g0.astimezone(UTC), g1 == g1.astimezone(UTC), g0 != g1.astimezone(UTC), hash(g0) == hash(g0.replace(fold=0)))
show("fold hash", lambda: hash(g1) == hash(g1.replace(fold=0)))

# ---- subclasses ----
class D(date):
    def extra(self):
        return "D"


class T(time):
    pass


class X(datetime):
    pass


class TD(timedelta):
    pass


for label, f in (("D()", lambda: D(2020, 1, 1)), ("D + td", lambda: type(D(2020, 1, 1) + timedelta(1)).__name__), ("D - td", lambda: type(D(2020, 1, 1) - timedelta(1)).__name__),
                 ("D fromordinal", lambda: type(D.fromordinal(5)).__name__), ("D fromisoformat", lambda: type(D.fromisoformat("2020-01-01")).__name__),
                 ("D today", lambda: type(D.today()).__name__), ("D replace", lambda: type(D(2020, 1, 1).replace(day=2)).__name__), ("D repr", lambda: repr(D(2020, 1, 1))),
                 ("D fromtimestamp", lambda: type(D.fromtimestamp(0)).__name__), ("D fromisocalendar", lambda: type(D.fromisocalendar(2020, 1, 1)).__name__),
                 ("D deepcopy", lambda: copy.deepcopy(D(2020, 1, 1))), ("D copy", lambda: type(copy.copy(D(2020, 1, 1))).__name__),
                 ("T repr", lambda: repr(T(1, tzinfo=UTC))), ("T replace", lambda: type(T(1).replace(hour=2)).__name__), ("T fromisoformat", lambda: type(T.fromisoformat("01:00")).__name__),
                 ("X now", lambda: type(X.now()).__name__), ("X combine", lambda: type(X.combine(d, t)).__name__), ("X + td", lambda: type(X(2020, 1, 1) + timedelta(1)).__name__),
                 ("X astimezone", lambda: type(X(2020, 1, 1, tzinfo=UTC).astimezone(tz5)).__name__), ("X fromtimestamp", lambda: type(X.fromtimestamp(0, UTC)).__name__),
                 ("X strptime", lambda: type(X.strptime("2020", "%Y")).__name__), ("X fromisoformat", lambda: type(X.fromisoformat("2020-01-01")).__name__),
                 ("X date", lambda: type(X(2020, 1, 1).date()).__name__), ("X repr", lambda: repr(X(2020, 1, 1, tzinfo=UTC, fold=1))), ("X - X", lambda: type(X(2020, 1, 2) - X(2020, 1, 1)).__name__),
                 ("TD()", lambda: TD(1)), ("TD + td", lambda: type(TD(1) + timedelta(1)).__name__), ("TD * 2", lambda: type(TD(1) * 2).__name__), ("TD neg", lambda: type(-TD(1)).__name__),
                 ("TD abs", lambda: type(abs(TD(-1))).__name__), ("TD repr", lambda: repr(TD(1))), ("TD deepcopy", lambda: copy.deepcopy(TD(1, 2, 3))),
                 ("D dict", lambda: (setattr(D(2020, 1, 1), "z", 1), vars(D(2020, 1, 1)))[1]), ("date dict", lambda: setattr(date(2020, 1, 1), "z", 1)),
                 ("D extra", lambda: D(2020, 1, 1).extra()), ("weakref date", lambda: __import__("weakref").ref(date(2020, 1, 1))),
                 ("weakref D", lambda: type(__import__("weakref").ref(D(2020, 1, 1))).__name__)):
    show("sub " + label, f)


class NewD(date):
    def __new__(cls, *args):
        self = super().__new__(cls, 2000, 1, 1)
        self.args = args
        return self


show("sub NewD fromordinal", lambda: (lambda v: (type(v).__name__, v, getattr(v, "args", None)))(NewD.fromordinal(5)))
show("sub NewD + td", lambda: type(NewD() + timedelta(1)).__name__)

# ---- pickling (its reduce, as pickle asks it; pickle itself is not compiled yet) and copying ----
for value in (timedelta(1, 2, 3), date(2020, 2, 29), time(1, 2, 3, 4), time(1, 2, 3, 4, UTC, fold=1), datetime(2020, 2, 29, 1, 2, 3, 4),
              datetime(2020, 2, 29, 1, 2, 3, 4, tz5, fold=1), UTC, tz5, date.min, datetime.max):
    reduced = [value.__reduce_ex__(p) for p in range(6)]
    back = [r[0](*r[1]) for r in reduced]
    print("reduce", repr(value), reduced, all(v == value and type(v) is type(value) for v in back), copy.deepcopy(value) == value,
          copy.copy(value) == value)
show("time reduce", lambda: time(1).__reduce__())
show("datetime getstate", lambda: datetime(2020, 1, 1).__getstate__())
show("date getstate", lambda: date(2020, 1, 1).__getstate__())

# ---- what the classes and their members are ----
for cls in (date, datetime, time, timedelta, timezone, tzinfo):
    print("members", cls.__name__, sorted((k, type(v).__name__) for k, v in vars(cls).items() if k != "__doc__"))
    print("doc", cls.__name__, (cls.__doc__ or "").splitlines()[:1])
for f in (date.fromisoformat, datetime.now, date.today, time.isoformat, datetime.astimezone, timedelta.total_seconds, date.replace, timezone.utcoffset,
          timedelta.__add__, date.__dict__["today"], timedelta.__dict__["days"], date.__dict__["year"], date.__new__):
    print("method", getattr(f, "__qualname__", None), type(f).__name__, (f.__doc__ or "").splitlines()[:1])
print("end")
'''


def test_datetime_answers_as_cpython() -> None:
    same(ROWS, hashseed="0")                 # a naive date's, time's and datetime's hash is their bytes' SipHash


if __name__ == "__main__":
    test_datetime_answers_as_cpython()
    print("ok")
