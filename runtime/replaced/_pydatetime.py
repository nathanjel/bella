"""The functions of _pydatetime (CPython 3.15.2, Lib/_pydatetime.py) that datetime's adaptation replaces (manifest.toml
[adaptations] and [replaced]), so that the compiled datetime does what CPython's C module does where the Python version
differs and a program sees it in ordinary use (review R51, RL-1129; the author's decision of 2026-12-03, B): each def stands
for the one of the same qualified name, whose signature it repeats; the frontend puts its body there and keeps CPython's
docstring (pipeline/l1/frontend.py, replace_functions).

* A repr names the class as tp_name does: a subclass by its __name__, where the Python version uses its __qualname__
  (Modules/_datetimemodule.c: delta_repr, date_repr, time_repr, datetime_repr).
* A datetime's repr gives fold before tzinfo (datetime_repr), as time's gives tzinfo first (time_repr, unchanged).
* A date hashes its four bytes of data and an aware time the timedelta of its time less its offset (date_hash, time_hash:
  generic_hash, delta_subtract), where the Python version hashes a tuple, and a time with a zero offset or an offset of
  seconds as a naive one: a set of dates iterates in CPython's order.
* date - datetime and datetime - date are no subtraction of the date's (date_subtract: NotImplemented when either operand
  is a datetime), so the operator raises TypeError.
* An order between a naive and an aware time or datetime raises TypeError in the C module's words (time_richcompare,
  datetime_richcompare: "can't compare offset-naive and offset-aware ..."; review S52, RL-1168).
* The six classes have the C types' tp_names, "datetime.date" and the others (`__bella_tp_name__`: the frontend sets it after the
  class statement), so the messages that name a type name them as the C module's do; `__name__` stays the bare name (RL-1168).
* The tzinfo checks, strftime's, combine's, timezone's and fromordinal's argument checks, and datetime - datetime of a naive and
  an aware one, raise in the C module's words (`__bella_type_name__`: the type's tp_name; RL-1168)."""
# ruff: noqa: N801, F821


def _check_tzinfo_arg(tz):  # type: ignore[no-untyped-def]
    if tz is not None and not isinstance(tz, tzinfo):
        raise TypeError("tzinfo argument must be None or of a tzinfo subclass, not type "  # check_tzinfo_subclass
                        + repr(__bella_type_name__(tz)))


class timedelta:
    __bella_tp_name__ = "datetime.timedelta"

    def __repr__(self):  # type: ignore[no-untyped-def]
        args = []
        if self._days:
            args.append("days=%d" % self._days)  # noqa: UP031  # CPython's text
        if self._seconds:
            args.append("seconds=%d" % self._seconds)  # noqa: UP031
        if self._microseconds:
            args.append("microseconds=%d" % self._microseconds)  # noqa: UP031
        if not args:
            args.append('0')
        return "%s%s(%s)" % (_get_class_module(self),  # type: ignore[name-defined]  # noqa: UP031
                             self.__class__.__name__,
                             ', '.join(args))


class date:
    __bella_tp_name__ = "datetime.date"

    def __repr__(self):  # type: ignore[no-untyped-def]
        return "%s%s(%d, %d, %d)" % (_get_class_module(self),  # type: ignore[name-defined]  # noqa: UP031
                                     self.__class__.__name__,
                                     self._year,
                                     self._month,
                                     self._day)

    def __hash__(self):  # type: ignore[no-untyped-def]
        if self._hashcode == -1:
            self._hashcode = hash(self._getstate()[0])   # date_hash: the data's bytes
        return self._hashcode

    def __sub__(self, other):  # type: ignore[no-untyped-def]
        if isinstance(self, datetime) or isinstance(other, datetime):  # type: ignore[name-defined]  # date_subtract
            return NotImplemented
        if isinstance(other, timedelta):  # type: ignore[name-defined]
            return self + timedelta(-other.days)  # type: ignore[name-defined]
        if isinstance(other, date):
            days1 = self.toordinal()
            days2 = other.toordinal()
            return timedelta(days1 - days2)  # type: ignore[name-defined]
        return NotImplemented

    def fromordinal(cls, n):  # type: ignore[no-untyped-def]
        n = _index(n)                            # PyArg_ParseTuple's "i:fromordinal", then date_fromordinal's check
        if not -(1 << 31) <= n < (1 << 31):
            raise OverflowError("Python int too large to convert to C int")
        if n < 1:
            raise ValueError("ordinal must be >= 1")
        y, m, d = _ord2ymd(n)
        return cls(y, m, d)

    def strftime(self, format):  # type: ignore[no-untyped-def]
        if not isinstance(format, str):         # the clinic's "U" converter
            raise TypeError("strftime() argument 'format' must be str, not " + __bella_type_name__(format))
        return _wrap_strftime(self, format, self.timetuple())


class time:
    __bella_tp_name__ = "datetime.time"

    def __hash__(self):  # type: ignore[no-untyped-def]
        if self._hashcode == -1:
            if self.fold:
                t = self.replace(fold=0)
            else:
                t = self
            tzoff = t.utcoffset()
            if tzoff is None:                            # time_hash: a naive time's data bytes
                self._hashcode = hash(t._getstate()[0])
            else:                                        # an aware one's: the timedelta of its time less the offset
                self._hashcode = hash(timedelta(0, self.hour * 3600 + self.minute * 60 + self.second,  # type: ignore[name-defined]
                                                self.microsecond) - tzoff)
        return self._hashcode

    def __repr__(self):  # type: ignore[no-untyped-def]
        if self._microsecond != 0:
            s = ", %d, %d" % (self._second, self._microsecond)  # noqa: UP031
        elif self._second != 0:
            s = ", %d" % self._second  # noqa: UP031
        else:
            s = ""
        s = "%s%s(%d, %d%s)" % (_get_class_module(self),  # type: ignore[name-defined]  # noqa: UP031
                                self.__class__.__name__,
                                self._hour, self._minute, s)
        if self._tzinfo is not None:
            assert s[-1:] == ")"
            s = s[:-1] + ", tzinfo=%r" % self._tzinfo + ")"  # noqa: UP031
        if self._fold:
            assert s[-1:] == ")"
            s = s[:-1] + ", fold=1)"
        return s

    def _cmp(self, other, allow_mixed=False):  # type: ignore[no-untyped-def]
        assert isinstance(other, time)
        mytz = self._tzinfo
        ottz = other._tzinfo
        myoff = otoff = None

        if mytz is ottz:
            base_compare = True
        else:
            myoff = self.utcoffset()
            otoff = other.utcoffset()
            base_compare = myoff == otoff

        if base_compare:
            return _cmp((self._hour, self._minute, self._second,
                         self._microsecond),
                        (other._hour, other._minute, other._second,
                         other._microsecond))
        if myoff is None or otoff is None:
            if allow_mixed:
                return 2 # arbitrary non-zero value
            else:
                raise TypeError("can't compare offset-naive and offset-aware times")  # time_richcompare's words
        myhhmm = self._hour * 60 + self._minute - myoff//timedelta(minutes=1)
        othhmm = other._hour * 60 + other._minute - otoff//timedelta(minutes=1)
        return _cmp((myhhmm, self._second, self._microsecond),
                    (othhmm, other._second, other._microsecond))

    def strftime(self, format):  # type: ignore[no-untyped-def]
        if not isinstance(format, str):         # the clinic's "U" converter
            raise TypeError("strftime() argument 'format' must be str, not " + __bella_type_name__(format))
        timetuple = (1900, 1, 1,
                     self._hour, self._minute, self._second,
                     0, 1, -1)
        return _wrap_strftime(self, format, timetuple)


class datetime:
    __bella_tp_name__ = "datetime.datetime"

    def __repr__(self):  # type: ignore[no-untyped-def]
        L = [self._year, self._month, self._day,  # noqa: N806  # These are never zero
             self._hour, self._minute, self._second, self._microsecond]
        if L[-1] == 0:
            del L[-1]
        if L[-1] == 0:
            del L[-1]
        s = "%s%s(%s)" % (_get_class_module(self),  # type: ignore[name-defined]  # noqa: UP031
                          self.__class__.__name__,
                          ", ".join(map(str, L)))
        if self._fold:                                   # datetime_repr: fold, then tzinfo
            assert s[-1:] == ")"
            s = s[:-1] + ", fold=1)"
        if self._tzinfo is not None:
            assert s[-1:] == ")"
            s = s[:-1] + ", tzinfo=%r" % self._tzinfo + ")"  # noqa: UP031
        return s

    def _cmp(self, other, allow_mixed=False):  # type: ignore[no-untyped-def]
        assert isinstance(other, datetime)
        mytz = self._tzinfo
        ottz = other._tzinfo
        myoff = otoff = None

        if mytz is ottz:
            base_compare = True
        else:
            myoff = self.utcoffset()
            otoff = other.utcoffset()
            # Assume that allow_mixed means that we are called from __eq__
            if allow_mixed:
                if myoff != self.replace(fold=not self.fold).utcoffset():
                    return 2
                if otoff != other.replace(fold=not other.fold).utcoffset():
                    return 2
            base_compare = myoff == otoff

        if base_compare:
            return _cmp((self._year, self._month, self._day,
                         self._hour, self._minute, self._second,
                         self._microsecond),
                        (other._year, other._month, other._day,
                         other._hour, other._minute, other._second,
                         other._microsecond))
        if myoff is None or otoff is None:
            if allow_mixed:
                return 2 # arbitrary non-zero value
            else:
                raise TypeError("can't compare offset-naive and offset-aware datetimes")  # datetime_richcompare's words
        # XXX What follows could be done more efficiently...
        diff = self - other     # this will take offsets into account
        if diff.days < 0:
            return -1

    def combine(cls, date, time, tzinfo=True):  # type: ignore[no-untyped-def]
        if not isinstance(date, _date_class):    # the clinic's subclass_of converters
            raise TypeError("combine() argument 'date' must be datetime.date, not " + __bella_type_name__(date))
        if not isinstance(time, _time_class):
            raise TypeError("combine() argument 'time' must be datetime.time, not " + __bella_type_name__(time))
        if tzinfo is True:
            tzinfo = time.tzinfo
        return cls(date.year, date.month, date.day,
                   time.hour, time.minute, time.second, time.microsecond,
                   tzinfo, fold=time.fold)

    def astimezone(self, tz=None):  # type: ignore[no-untyped-def]
        if tz is None:
            tz = self._local_timezone()
        elif not isinstance(tz, tzinfo):
            raise TypeError("tzinfo argument must be None or of a tzinfo subclass, not type "  # check_tzinfo_subclass
                            + repr(__bella_type_name__(tz)))

        mytz = self.tzinfo
        if mytz is None:
            mytz = self._local_timezone()
            myoffset = mytz.utcoffset(self)
        else:
            myoffset = mytz.utcoffset(self)
            if myoffset is None:
                mytz = self.replace(tzinfo=None)._local_timezone()
                myoffset = mytz.utcoffset(self)

        if tz is mytz:
            return self

        # Convert self to UTC, and attach the new time zone object.
        utc = (self - myoffset).replace(tzinfo=tz)

        # Convert from UTC to tz's local time.
        return tz.fromutc(utc)

    def __sub__(self, other):  # type: ignore[no-untyped-def]
        "Subtract two datetimes, or a datetime and a timedelta."
        if not isinstance(other, datetime):
            if isinstance(other, timedelta):
                return self + -other
            return NotImplemented

        days1 = self.toordinal()
        days2 = other.toordinal()
        secs1 = self._second + self._minute * 60 + self._hour * 3600
        secs2 = other._second + other._minute * 60 + other._hour * 3600
        base = timedelta(days1 - days2,
                         secs1 - secs2,
                         self._microsecond - other._microsecond)
        if self._tzinfo is other._tzinfo:
            return base
        myoff = self.utcoffset()
        otoff = other.utcoffset()
        if myoff == otoff:
            return base
        if myoff is None or otoff is None:
            raise TypeError("can't subtract offset-naive and offset-aware datetimes")  # datetime_subtract's words
        return base + otoff - myoff


class tzinfo:
    __bella_tp_name__ = "datetime.tzinfo"


class timezone:
    __bella_tp_name__ = "datetime.timezone"
    _Omitted = object()                          # the name the default below reads; the default itself stays CPython's

    def __new__(cls, offset, name=_Omitted):  # type: ignore[no-untyped-def]
        if not isinstance(offset, timedelta):    # the clinic's converters
            raise TypeError("timezone() argument 'offset' must be datetime.timedelta, not " + __bella_type_name__(offset))
        if name is cls._Omitted:
            if not offset:
                return cls.utc
            name = None
        elif not isinstance(name, str):
            raise TypeError("timezone() argument 'name' must be str, not " + __bella_type_name__(name))
        if not cls._minoffset <= offset <= cls._maxoffset:
            raise ValueError("offset must be a timedelta "
                             "strictly between -timedelta(hours=24) and "
                             f"timedelta(hours=24), not {offset!r}")
        return cls._create(offset, name)
