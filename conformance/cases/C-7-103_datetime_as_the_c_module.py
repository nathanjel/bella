# clause: C-7-103
# spec: section 7
# status: P1
# source: Modules/_datetimemodule.c (date_hash, time_hash: generic_hash, delta_subtract; date_repr, time_repr, datetime_repr,
#         delta_repr: tp_name, append_keyword_fold before append_keyword_tzinfo; date_subtract)
"""Review R51 (RL-1129; the author's decision of 2026-12-03, B): datetime is compiled from CPython's Python version, and where it
differs from the C module in what a program meets in ordinary use, it does what the C module does. A date hashes its four
bytes of data, so a set of dates iterates in CPython's order; an aware time hashes the timedelta of its time less its offset
(a zero offset and an offset of seconds included); a repr names a subclass by its __name__; a datetime's repr gives fold
before tzinfo; a date minus a datetime, or a datetime minus a date, is a TypeError."""
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta, timezone


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except Exception as e:  # noqa: BLE001  # the row shows what any raise is
        print(label, type(e).__name__)


show("date hash", lambda: hash(date(2024, 2, 29)))
show("date set", lambda: list({date(2024, 1, d) for d in range(1, 9)}))
show("datetime set", lambda: list({datetime(2024, 1, d, 12) for d in range(1, 6)}))
show("naive time hash", lambda: (hash(time(1, 2, 3, 4)), hash(time(1, 2, 3, 4, fold=1))))
show("aware time hash", lambda: hash(time(1, 2, 3, 4, tzinfo=timezone(timedelta(hours=-5, minutes=-30)))))
show("utc time hash", lambda: hash(time(1, 2, 3, 4, tzinfo=UTC)))
show("seconds offset hash", lambda: hash(time(1, 2, 3, 4, tzinfo=timezone(timedelta(hours=1, seconds=15, microseconds=7)))))
show("equal times hash", lambda: hash(time(12, tzinfo=timezone(timedelta(hours=1)))) == hash(time(11, tzinfo=UTC)))
show("time set", lambda: sorted(str(t) for t in {time(h, tzinfo=UTC) for h in range(4)}))
show("datetime repr", lambda: repr(datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC, fold=1)))
show("time repr", lambda: repr(time(3, 4, 5, tzinfo=UTC, fold=1)))
show("date minus datetime", lambda: date(2024, 1, 31) - datetime(2023, 1, 1))
show("datetime minus date", lambda: datetime(2024, 1, 31) - date(2023, 1, 1))  # type: ignore[operator]
show("date minus date", lambda: date(2024, 1, 31) - date(2023, 1, 1))
show("date sub datetime", lambda: date.__sub__(date(2024, 1, 31), datetime(2023, 1, 1)))


class Top(date):
    pass


class Outer:
    class Nested(timedelta):
        pass

    class Moment(datetime):
        pass

    class Clock(time):
        pass


def make() -> date:
    class Local(date):
        pass

    return Local(2020, 1, 2)


show("subclass reprs", lambda: [repr(Top(2020, 1, 2)), repr(Outer.Nested(1)), repr(make()),
                                repr(Outer.Moment(2020, 1, 2, 3)), repr(Outer.Clock(3, 4))])
show("base reprs", lambda: [repr(date(2020, 1, 2)), repr(timedelta(days=1, seconds=2)), repr(time(1)), repr(datetime(2020, 1, 2))])
