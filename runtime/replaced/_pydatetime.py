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
  datetime_richcompare: "can't compare offset-naive and offset-aware ..."; review S52, RL-1168)."""
# ruff: noqa: N801, F821


class timedelta:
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


class time:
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


class datetime:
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
