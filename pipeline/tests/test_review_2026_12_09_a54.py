"""Review A54 of 2026-12-09 (phase 2's B3, 62e4d53: `_datetime` in C++), compiled against CPython: one program for each finding.

codex (gpt-6.2-astra) read `runtime/src/datetime.cpp` against `Modules/_datetimemodule.c`; the review log has its eight findings
as RL-1187 to RL-1194, of which RL-1193 (an import through a replaced `__import__`) is D-35's and has no row here. Each program
is the report's reproduction, widened where the finding was one of a class, run under CPython and compiled: standard output,
the exit status and standard error must agree.

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_09_a54
"""
from __future__ import annotations

from typing import Any

from pipeline.tests.test_review_2026_11_19 import same

FINDINGS: list[tuple[str, str, str]] = [
    ('RL-1187', "_PyLong_AsTime_t rewords any OverflowError of the conversion, an __index__'s own included", r'''
from datetime import UTC, date, datetime

class Index:
    def __init__(self, exc):
        self.exc = exc
    def __index__(self):
        raise self.exc

class Big:
    def __index__(self):
        return 2**70

def show(label, f):
    try:
        print(label, f())
    except Exception as e:
        print(label, type(e).__name__, e)

for exc in (OverflowError("custom"), ValueError("other"), TypeError("kind")):
    show("datetime " + type(exc).__name__, lambda: datetime.fromtimestamp(Index(exc), UTC))
    show("date " + type(exc).__name__, lambda: date.fromtimestamp(Index(exc)))
show("big datetime", lambda: datetime.fromtimestamp(Big(), UTC))
show("big date", lambda: date.fromtimestamp(Big()))
show("int past time_t", lambda: datetime.fromtimestamp(2**63, UTC))
show("float past time_t", lambda: datetime.fromtimestamp(1e300, UTC))
'''),
    ('RL-1188', "wrap_strftime reads the year with PySequence_GetItem: a mapping is no sequence", r'''
import types
from datetime import date

class M(dict):
    pass

class G:
    def __getitem__(self, i):
        return 12

values = (("dict", {0: 12}), ("mappingproxy", types.MappingProxyType({0: 12})), ("frozendict", frozendict({0: 12})), ("set", {1}),
          ("int", 5), ("list", [12]), ("dict subclass", M({0: 12})), ("getitem class", G()), ("str", "x"))
for label, value in values:
    class D(date):
        def timetuple(self, value=value):
            return value
    for fmt in ("%Y", "%H"):
        try:
            print(label, fmt, D(1, 1, 1).strftime(fmt))
        except Exception as e:
            print(label, fmt, type(e).__name__, e)
'''),
    ('RL-1189', "a program's subclass's reflected operator is asked after the other operand's slot declines", r'''
from datetime import date, datetime, timedelta

class TD(timedelta):
    def __rmul__(self, x): return "td rmul"
    def __radd__(self, x): return "td radd"
    def __rsub__(self, x): return "td rsub"
    def __rtruediv__(self, x): return "td rtruediv"
    def __rfloordiv__(self, x): return "td rfloordiv"
    def __rmod__(self, x): return "td rmod"
    def __rdivmod__(self, x): return "td rdivmod"

class Plain(timedelta):
    pass

class DS(date):
    def __radd__(self, x): return "date radd"
    def __rsub__(self, x): return "date rsub"

class DTS(datetime):
    def __radd__(self, x): return "datetime radd"
    def __rsub__(self, x): return "datetime rsub"

class PlainD(date):
    pass

rows = [
    ("2*TD", lambda: 2 * TD(1)), ("2.5*TD", lambda: 2.5 * TD(1)), ("td+TD", lambda: timedelta(1) + TD(1)),
    ("td-TD", lambda: timedelta(1) - TD(1)), ("td/TD", lambda: timedelta(1) / TD(1)), ("td//TD", lambda: timedelta(1) // TD(1)),
    ("td%TD", lambda: timedelta(1) % TD(1)), ("divmod td TD", lambda: divmod(timedelta(5), TD(2))),
    ("td+DS", lambda: timedelta(1) + DS(2020, 1, 1)), ("date-DS", lambda: date(2020, 1, 2) - DS(2020, 1, 1)),
    ("td+DTS", lambda: timedelta(1) + DTS(2020, 1, 1)), ("dt-DTS", lambda: datetime(2020, 1, 2) - DTS(2020, 1, 1)),
    ("2*Plain", lambda: 2 * Plain(1)), ("Plain*2", lambda: Plain(1) * 2), ("2.5*Plain", lambda: 2.5 * Plain(1)),
    ("td+Plain", lambda: timedelta(1) + Plain(1)), ("Plain+td", lambda: Plain(1) + timedelta(1)),
    ("td+PlainD", lambda: timedelta(1) + PlainD(2020, 1, 1)), ("PlainD+td", lambda: PlainD(2020, 1, 1) + timedelta(1)),
    ("PlainD-PlainD", lambda: PlainD(2020, 1, 3) - PlainD(2020, 1, 1)), ("PlainD-td", lambda: PlainD(2020, 1, 3) - timedelta(1)),
    ("PlainD+int", lambda: PlainD(2020, 1, 1) + 1), ("3*PlainD", lambda: 3 * PlainD(2020, 1, 1)), ("neg", lambda: -Plain(1)),
    ("abs", lambda: abs(Plain(-1))), ("td<TD", lambda: timedelta(1) < TD(2)), ("divmod Plain", lambda: divmod(Plain(5), timedelta(2))),
]
for label, f in rows:
    try:
        r = f()
        print(label, type(r).__name__, r)
    except Exception as e:
        print(label, type(e).__name__, e)
'''),
    ('RL-1190', "timezone's repr asks the offset's repr before the name's", r'''
from datetime import timedelta, timezone

class Offset(timedelta):
    def __repr__(self):
        print("offset")
        return "offset"

class Name(str):
    def __repr__(self):
        print("name")
        return "name"

print(repr(timezone(Offset(hours=1), Name("x"))))
print(repr(timezone(Offset(hours=1))))
'''),
    ('RL-1191', "the first divmod's tuple is let go of before the second divmod", r'''
from datetime import timedelta

events = []

class Trace(tuple):
    def __del__(self):
        events.append("release")

class Quot(int):
    def __divmod__(self, x):
        events.append("second")
        return (0, 0)

class Micros(int):
    def __divmod__(self, x):
        return Trace((Quot(0), 0))

class Factor(int):
    def __mul__(self, x):
        return Micros(1)

print(timedelta.resolution * Factor(1))
print(events)
'''),
    ('RL-1192', "a class method's argument errors name the class it is bound to", r'''
import warnings
from datetime import date, datetime, time

warnings.simplefilter("ignore")

class DD(date):
    pass

class TT(time):
    pass

def show(label, f):
    try:
        print(label, f())
    except Exception as e:
        print(label, type(e).__name__, e)

show("fromordinal kw", lambda: datetime.fromordinal(bogus=1))
show("fromordinal none", lambda: DD.fromordinal())
show("today arg", lambda: DD.today(1))
show("fromtimestamp none", lambda: DD.fromtimestamp())
show("fromisoformat two", lambda: DD.fromisoformat("a", "b"))
show("time fromisoformat kw", lambda: TT.fromisoformat(string="x"))
show("utcnow arg", lambda: datetime.utcnow(1))
show("utcfromtimestamp none", lambda: datetime.utcfromtimestamp())
show("strptime kw", lambda: DD.strptime("2020", format="%Y"))
show("strptime count", lambda: DD.strptime("2020"))
show("method direct", lambda: datetime(2020, 1, 1).weekday(1))
show("method unbound", lambda: date.weekday(DD(2020, 1, 1), 1))
'''),
    ('RL-1194', "each class's dict is in CPython's order", r'''
from datetime import date, datetime, time, timedelta, timezone, tzinfo

for cls in (date, datetime, time, timedelta, tzinfo, timezone, type(date(2020, 1, 1).isocalendar())):
    print(cls.__name__, list(vars(cls)))
'''),
]


def pytest_generate_tests(metafunc: Any) -> None:
    if "finding" in metafunc.fixturenames:
        metafunc.parametrize("finding", FINDINGS, ids=[f"{rl}-{name}" for rl, name, _ in FINDINGS])


def test_finding(finding: tuple[str, str, str]) -> None:
    same(finding[2])


if __name__ == "__main__":
    for item in FINDINGS:
        test_finding(item)
    print("ok")
