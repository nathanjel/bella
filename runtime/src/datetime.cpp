// _datetime in C++ (phase 2's B3, the author's C on RL-1168, 2026-12-08): Modules/_datetimemodule.c of CPython 3.15.2,
// transcribed. Its types are native kinds over Extensible, since a program's class may derive from date, time, datetime,
// timedelta and tzinfo (timezone is final): Delta, Date, DateTime (its struct extends Date's, as the C's datetime extends date),
// Time, TZInfo and TimeZone. As in CPython none of them is tracked by the collector (no tp_traverse: a cycle through a
// datetime's tzinfo is never collected there either); a program's subclass has its dict and weak references traversed. The
// C's arithmetic keeps its split: where it calls PyNumber_* a program's int or float subclass is asked (binary()), where it
// works on the int's value (_PyLong_DivmodNear, its own int fields) the value is used.
#include <algorithm>
#include <array>
#include <cerrno>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <optional>
#include <string>

#include "bella/runtime.hpp"

namespace bella {
namespace {

constexpr int MINYEAR = 1, MAXYEAR = 9999, MAXORDINAL = 3652059, MAX_DELTA_DAYS = 999999999;

// ---- the objects ----

DeltaObject* delta(Obj o) { return static_cast<DeltaObject*>(o.object()); }
DateObject* date_of(Obj o) { return static_cast<DateObject*>(o.object()); }
DateTimeObject* dt_of(Obj o) { return static_cast<DateTimeObject*>(o.object()); }
TimeObject* time_of(Obj o) { return static_cast<TimeObject*>(o.object()); }
TimeZoneObject* tz_of(Obj o) { return static_cast<TimeZoneObject*>(o.object()); }
const Types& T() { return types(); }
bool delta_check(Obj o) { return is_kind(o, Kind::Delta); }                                   // PyDelta_Check
bool date_check(Obj o) { return is_kind(o, Kind::Date) || is_kind(o, Kind::DateTime); }       // PyDate_Check
bool datetime_check(Obj o) { return is_kind(o, Kind::DateTime); }                             // PyDateTime_Check
bool time_check(Obj o) { return is_kind(o, Kind::Time); }                                     // PyTime_Check
bool tzinfo_check(Obj o) { return o.is_object() && is_subclass(type_of(o), T().tzinfo_); }   // PyTZInfo_Check
bool timezone_check(Obj o) { return is_kind(o, Kind::TimeZone); }
bool str_check(Obj v) { return as_str(v) != nullptr; }                        // PyUnicode_Check

// ---- calling and converting, as the C's API calls do ----

void wrapper_args(Args a, const char* name, std::size_t n) {     // wrapper_call, check_num_args
    if (a.nkw != 0) raise_new("TypeError", std::string("wrapper ") + name + "() takes no keyword arguments");
    if (a.npos != n)
        raise_new("TypeError", "expected " + std::to_string(n) + " argument" + (n == 1 ? "" : "s") + ", got " + std::to_string(a.npos));
}
Ref call_method(Obj self, const Str* name, std::initializer_list<Obj> args = {}) {   // PyObject_CallMethod
    Ref method = getattr(self, name);
    return invoke(method.get(), args);
}
std::string tp_name(Obj v) { return type_of(v)->name; }                                     // Py_TYPE(v)->tp_name
std::string tp_name_200(Obj v) {
    std::string n = tp_name(v);
    return n.size() > 200 ? n.substr(0, 200) : n;
}
int as_c_int(Obj v) {                            // PyLong_AsInt: an int, or __index__'s, within a C int
    Ref i = is_int(v) ? Ref::share(v) : int_index_of(v);
    std::int64_t out = 0;
    if (!int_fits_i64(i.get(), out) || out < INT32_MIN || out > INT32_MAX) raise_new("OverflowError", "Python int too large to convert to C int");
    return static_cast<int>(out);
}
std::int64_t as_c_long(Obj v) {                  // PyLong_AsLong
    Ref i = is_int(v) ? Ref::share(v) : int_index_of(v);
    std::int64_t out = 0;
    if (!int_fits_i64(i.get(), out)) raise_new("OverflowError", "Python int too large to convert to C long");
    return out;
}
Ref empty_str() { return Ref::share(Obj::of(intern(""))); }
std::string fmt(const char* format, ...) __attribute__((format(printf, 1, 2)));
std::string fmt(const char* format, ...) {       // PyOS_snprintf into a string (the C's %d, %02d, ...)
    char buf[256];
    va_list va;
    va_start(va, format);
    int n = std::vsnprintf(buf, sizeof buf, format, va);
    va_end(va);
    if (n < 0) return std::string();
    if (static_cast<std::size_t>(n) < sizeof buf) return std::string(buf, static_cast<std::size_t>(n));
    std::string out(static_cast<std::size_t>(n) + 1, '\0');
    va_start(va, format);
    std::vsnprintf(out.data(), out.size(), format, va);
    va_end(va);
    out.resize(static_cast<std::size_t>(n));
    return out;
}
std::string repr_text(Obj v) {                   // %R
    Ref r = repr_of(v);
    return name_arg(r.get())->text;
}
std::string str_text(Obj v) {                    // %S
    Ref s = str_of(v);
    return name_arg(s.get())->text;
}

// ---- math utilities ----

int divmod_int(int x, int y, int* r) {           // divmod: floor division of C ints, the remainder in [0, y)
    int quo = x / y;
    *r = x - quo * y;
    if (*r < 0) {
        --quo;
        *r += y;
    }
    return quo;
}
// _PyLong_DivmodNear's quotient: the nearest integer to m / n, ties to even; two ints, by their values
Ref divide_nearest(Obj m, Obj n) {
    if (!is_int(m) || !is_int(n)) raise_new("TypeError", "non-integer arguments in division");
    Ref a = big_plain(m), b = big_plain(n);
    if (big_compare(b.get(), Obj::small(0)) == 0) raise_new("ZeroDivisionError", "division by zero");
    Ref qr = big_divmod(a.get(), b.get());       // floor: q, r with r of b's sign
    const auto& items = static_cast<Tuple*>(qr.get().object())->items;
    Ref q = Ref::share(items[0]), r = Ref::share(items[1]);
    Ref twice = big_binary(BinOp::Add, r.get(), r.get());
    int cmp = big_compare(twice.get(), b.get());
    bool b_positive = big_compare(b.get(), Obj::small(0)) > 0;
    bool greater_than_half = b_positive ? cmp > 0 : cmp < 0;
    Ref q_mod_2 = big_binary(BinOp::And, q.get(), Obj::small(1));
    bool q_odd = big_compare(q_mod_2.get(), Obj::small(0)) != 0;
    if (greater_than_half || (cmp == 0 && q_odd)) q = big_binary(BinOp::Add, q.get(), Obj::small(1));
    return q;
}

// ---- general calendrical helper functions ----

constexpr int days_in_month_table[] = {0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
constexpr int days_before_month_table[] = {0, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};
bool is_leap(int year) {
    const auto ayear = static_cast<unsigned int>(year);
    return ayear % 4 == 0 && (ayear % 100 != 0 || ayear % 400 == 0);
}
int days_in_month(int year, int month) { return month == 2 && is_leap(year) ? 29 : days_in_month_table[month]; }
int days_before_month(int year, int month) {
    int days = days_before_month_table[month];
    if (month > 2 && is_leap(year)) ++days;
    return days;
}
int days_before_year(int year) {
    int y = year - 1;
    return y * 365 + y / 4 - y / 100 + y / 400;
}
constexpr int DI4Y = 1461, DI100Y = 36524, DI400Y = 146097;
void ord_to_ymd(int ordinal, int* year, int* month, int* day) {
    --ordinal;
    int n400 = ordinal / DI400Y;
    int n = ordinal % DI400Y;
    *year = n400 * 400 + 1;
    int n100 = n / DI100Y;
    n = n % DI100Y;
    int n4 = n / DI4Y;
    n = n % DI4Y;
    int n1 = n / 365;
    n = n % 365;
    *year += n100 * 100 + n4 * 4 + n1;
    if (n1 == 4 || n100 == 4) {
        *year -= 1;
        *month = 12;
        *day = 31;
        return;
    }
    bool leapyear = n1 == 3 && (n4 != 24 || n100 == 3);
    *month = (n + 50) >> 5;
    int preceding = days_before_month_table[*month] + (*month > 2 && leapyear);
    if (preceding > n) {
        *month -= 1;
        preceding -= days_in_month(*year, *month);
    }
    n -= preceding;
    *day = n + 1;
}
int ymd_to_ord(int year, int month, int day) { return days_before_year(year) + days_before_month(year, month) + day; }
int weekday(int year, int month, int day) { return (ymd_to_ord(year, month, day) + 6) % 7; }
int iso_week1_monday(int year) {
    int first_day = ymd_to_ord(year, 1, 1);
    int first_weekday = (first_day + 6) % 7;
    int week1_monday = first_day - first_weekday;
    if (first_weekday > 3) week1_monday += 7;
    return week1_monday;
}
int iso_to_ymd(const int iso_year, const int iso_week, const int iso_day, int* year, int* month, int* day) {
    if (iso_year < MINYEAR || iso_year > MAXYEAR) return -4;
    if (iso_week <= 0 || iso_week >= 53) {
        bool out_of_range = true;
        if (iso_week == 53) {
            int first_weekday = weekday(iso_year, 1, 1);
            if (first_weekday == 3 || (first_weekday == 2 && is_leap(iso_year))) out_of_range = false;
        }
        if (out_of_range) return -2;
    }
    if (iso_day <= 0 || iso_day >= 8) return -3;
    int day_1 = iso_week1_monday(iso_year);
    int day_offset = (iso_week - 1) * 7 + iso_day - 1;
    ord_to_ymd(day_1 + day_offset, year, month, day);
    return 0;
}

// ---- range checkers ----

void check_delta_day_range(int days) {
    if (-MAX_DELTA_DAYS <= days && days <= MAX_DELTA_DAYS) return;
    raise_new("OverflowError", fmt("days=%d; must have magnitude <= %d", days, MAX_DELTA_DAYS));
}
void check_date_args(int year, int month, int day) {
    if (year < MINYEAR || year > MAXYEAR) raise_new("ValueError", fmt("year must be in %d..%d, not %d", MINYEAR, MAXYEAR, year));
    if (month < 1 || month > 12) raise_new("ValueError", fmt("month must be in 1..12, not %d", month));
    int dim = days_in_month(year, month);
    if (day < 1 || day > dim) raise_new("ValueError", fmt("day %i must be in range 1..%d for month %i in year %i", day, dim, month, year));
}
// check_time_args: its error's message, or none (the C sets the error and returns -1; fromisoformat's parser keeps it pending)
std::optional<std::string> time_args_error(int h, int m, int s, int us, int fold) {
    if (h < 0 || h > 23) return fmt("hour must be in 0..23, not %i", h);
    if (m < 0 || m > 59) return fmt("minute must be in 0..59, not %i", m);
    if (s < 0 || s > 59) return fmt("second must be in 0..59, not %i", s);
    if (us < 0 || us > 999999) return fmt("microsecond must be in 0..999999, not %i", us);
    if (fold != 0 && fold != 1) return fmt("fold must be either 0 or 1, not %i", fold);
    return std::nullopt;
}
void check_time_args(int h, int m, int s, int us, int fold) {
    if (auto e = time_args_error(h, m, s, us, fold)) raise_new("ValueError", *e);
}

// ---- normalisation utilities ----

void normalize_pair(int* hi, int* lo, int factor) {
    if (*lo < 0 || *lo >= factor) {
        const int num_hi = divmod_int(*lo, factor, lo);
        *hi = *hi + num_hi;
    }
}
void normalize_d_s_us(int* d, int* s, int* us) {
    if (*us < 0 || *us >= 1000000) normalize_pair(s, us, 1000000);
    if (*s < 0 || *s >= 24 * 3600) normalize_pair(d, s, 24 * 3600);
}
void normalize_y_m_d(int* y, int* m, int* d) {
    int dim = days_in_month(*y, *m);
    if (*d < 1 || *d > dim) {
        if (*d == 0) {
            --*m;
            if (*m > 0) {
                *d = days_in_month(*y, *m);
            } else {
                --*y;
                *m = 12;
                *d = 31;
            }
        } else if (*d == dim + 1) {
            ++*m;
            *d = 1;
            if (*m > 12) {
                *m = 1;
                ++*y;
            }
        } else {
            int ordinal = ymd_to_ord(*y, *m, 1) + *d - 1;
            if (ordinal < 1 || ordinal > MAXORDINAL) raise_new("OverflowError", "date value out of range");
            ord_to_ymd(ordinal, y, m, d);
            return;
        }
    }
    if (MINYEAR <= *y && *y <= MAXYEAR) return;
    raise_new("OverflowError", "date value out of range");
}
void normalize_date(int* year, int* month, int* day) { normalize_y_m_d(year, month, day); }
void normalize_datetime(int* year, int* month, int* day, int* hour, int* minute, int* second, int* microsecond) {
    normalize_pair(second, microsecond, 1000000);
    normalize_pair(minute, second, 60);
    normalize_pair(hour, minute, 60);
    normalize_pair(day, hour, 24);
    normalize_date(year, month, day);
}

// ---- string parsing utilities (fromisoformat's), over the C string: what follows the end is its NUL ----

bool is_digit(const char c) { return static_cast<unsigned int>(c - '0') < 10; }
const char* parse_digits(const char* ptr, int* var, std::size_t num_digits) {
    for (std::size_t i = 0; i < num_digits; ++i) {
        auto tmp = static_cast<unsigned int>(*(ptr++) - '0');
        if (tmp > 9) return nullptr;
        *var *= 10;
        *var += static_cast<int>(tmp);
    }
    return ptr;
}
int parse_isoformat_date(const char* dtstr, const std::size_t len, int* year, int* month, int* day) {
    const char* p = dtstr;
    p = parse_digits(p, year, 4);
    if (p == nullptr) return -1;
    const bool uses_separator = *p == '-';
    if (uses_separator) ++p;
    if (*p == 'W') {                             // an isocalendar-style date
        p++;
        int iso_week = 0, iso_day = 0;
        p = parse_digits(p, &iso_week, 2);
        if (p == nullptr) return -3;
        if (static_cast<std::size_t>(p - dtstr) < len) {
            if (uses_separator && *(p++) != '-') return -2;
            p = parse_digits(p, &iso_day, 1);
            if (p == nullptr) return -4;
        } else {
            iso_day = 1;
        }
        int rv = iso_to_ymd(*year, iso_week, iso_day, year, month, day);
        return rv ? -3 + rv : 0;
    }
    p = parse_digits(p, month, 2);
    if (p == nullptr) return -1;
    if (uses_separator && *(p++) != '-') return -2;
    p = parse_digits(p, day, 2);
    if (p == nullptr) return -1;
    return 0;
}
int parse_hh_mm_ss_ff(const char* tstr, const char* tstr_end, int* hour, int* minute, int* second, int* microsecond) {
    *hour = *minute = *second = *microsecond = 0;
    const char* p = tstr;
    const char* p_end = tstr_end;
    int* vals[3] = {hour, minute, second};
    bool has_separator = true;
    for (std::size_t i = 0; i < 3; ++i) {        // [HH[:?MM[:?SS]]]
        p = parse_digits(p, vals[i], 2);
        if (p == nullptr) return -3;
        char c = *(p++);
        if (i == 0) has_separator = c == ':';
        if (c == '.' || c == ',') {
            if (i < 2) return -3;                // a decimal mark on the hour or the minute
            if (p >= p_end) return -3;           // a decimal mark not followed by a digit
            break;
        }
        if (p >= p_end) return c != '\0';
        if (has_separator && c == ':') {
            if (i == 2) return -4;               // a malformed microsecond separator
            continue;
        }
        if (!has_separator) {
            --p;
        } else {
            return -4;                           // a malformed time separator
        }
    }
    auto len_remains = static_cast<std::size_t>(p_end - p);
    std::size_t to_parse = len_remains >= 6 ? 6 : len_remains;
    p = parse_digits(p, microsecond, to_parse);
    if (p == nullptr) return -3;
    static const int correction[] = {100000, 10000, 1000, 100, 10};
    if (to_parse < 6) *microsecond *= correction[to_parse - 1];
    while (is_digit(*p)) ++p;                    // the digits past six, truncated
    return *p != '\0';
}
// parse_isoformat_time: 0 no offset, 1 with one, -3 a time not parsed, -4 a bad separator, -5 a malformed zone, -6 the zone's
// fields out of range (the C leaves check_time_args's error pending then: `pending`)
int parse_isoformat_time(const char* dtstr, std::size_t dtlen, int* hour, int* minute, int* second, int* microsecond, int* tzoffset,
                         int* tzmicrosecond, std::optional<std::string>* pending) {
    const char* p = dtstr;
    const char* p_end = dtstr + dtlen;
    const char* tzinfo_pos = p;
    do {
        if (*tzinfo_pos == 'Z' || *tzinfo_pos == '+' || *tzinfo_pos == '-') break;
    } while (++tzinfo_pos < p_end);
    int rv = parse_hh_mm_ss_ff(dtstr, tzinfo_pos, hour, minute, second, microsecond);
    if (rv < 0) return rv;
    if (tzinfo_pos == p_end) return rv == 1 ? -5 : 0;   // no zone: anything left over is an error
    if (*tzinfo_pos == 'Z') {                    // UTC
        *tzoffset = 0;
        *tzmicrosecond = 0;
        return *(tzinfo_pos + 1) != '\0' ? -5 : 1;
    }
    int tzsign = *tzinfo_pos == '-' ? -1 : 1;
    tzinfo_pos++;
    int tzhour = 0, tzminute = 0, tzsecond = 0;
    rv = parse_hh_mm_ss_ff(tzinfo_pos, p_end, &tzhour, &tzminute, &tzsecond, tzmicrosecond);
    if (auto e = time_args_error(tzhour, tzminute, tzsecond, *tzmicrosecond, 0)) {
        *pending = e;
        return -6;
    }
    *tzoffset = tzsign * ((tzhour * 3600) + (tzminute * 60) + tzsecond);
    *tzmicrosecond *= tzsign;
    return rv ? -5 : 1;
}

// ---- the singletons: timedelta(0) and timezone.utc, static objects of the exact types in the C ----

Obj& zero_delta() {
    static Obj z;
    return z;
}
Obj& utc_timezone() {
    static Obj u;
    return u;
}

// ---- object creation (the C's tp_alloc of the type: an object of the kind its nearest datetime type has) ----

Extensible* allocate(ClassObject* type) {        // type->tp_alloc(type, ...)
    const Types& t = T();
    for (const ClassObject* k : type->mro) {
        if (k == t.datetime_) return new DateTimeObject(type);
        if (k == t.date_) return new DateObject(type);
        if (k == t.time_) return new TimeObject(type);
        if (k == t.timedelta_) return new DeltaObject(type);
        if (k == t.timezone_) return new TimeZoneObject(type);
        if (k == t.tzinfo_) return new TZInfoObject(type);
    }
    throw std::logic_error("datetime: allocating an object of no datetime type");
}
Ref new_date_ex(int year, int month, int day, ClassObject* type) {
    check_date_args(year, month, day);
    Ref self = own(allocate(type));
    DateObject* d = date_of(self.get());
    d->hashcode = -1;
    d->year = year;
    d->month = month;
    d->day = day;
    return self;
}
Ref new_date(int year, int month, int day) { return new_date_ex(year, month, day, T().date_); }
Ref new_datetime_ex2(int year, int month, int day, int hour, int minute, int second, int usecond, Obj tzinfo, int fold, ClassObject* type);
void check_tzinfo_subclass(Obj p) {
    if (p == None() || tzinfo_check(p)) return;
    raise_new("TypeError", "tzinfo argument must be None or of a tzinfo subclass, not type '" + tp_name(p) + "'");
}
Ref new_datetime_ex(int year, int month, int day, int hour, int minute, int second, int usecond, Obj tzinfo, ClassObject* type) {
    return new_datetime_ex2(year, month, day, hour, minute, second, usecond, tzinfo, 0, type);
}
Ref new_date_subclass_ex(int year, int month, int day, ClassObject* cls) {   // the two fast paths, else the class called
    if (cls == T().date_) return new_date_ex(year, month, day, cls);
    if (cls == T().datetime_) return new_datetime_ex(year, month, day, 0, 0, 0, 0, None(), cls);
    Ref y = int_from_i64(year), m = int_from_i64(month), d = int_from_i64(day);
    return invoke(Obj::of(cls), {y.get(), m.get(), d.get()});
}
void set_tzinfo(Obj& field, Obj tzinfo) {        // hastzinfo and the member: None is no tzinfo
    if (tzinfo == None()) return;
    incref(tzinfo);
    field = tzinfo;
}
Ref new_datetime_ex2(int year, int month, int day, int hour, int minute, int second, int usecond, Obj tzinfo, int fold, ClassObject* type) {
    check_date_args(year, month, day);
    check_time_args(hour, minute, second, usecond, fold);
    check_tzinfo_subclass(tzinfo);
    Ref self = own(allocate(type));
    DateTimeObject* d = dt_of(self.get());
    d->hashcode = -1;
    d->year = year;
    d->month = month;
    d->day = day;
    d->hour = hour;
    d->minute = minute;
    d->second = second;
    d->microsecond = usecond;
    set_tzinfo(d->tzinfo, tzinfo);
    d->fold = fold;
    return self;
}
Ref new_datetime(int y, int m, int d, int hh, int mm, int ss, int us, Obj tzinfo, int fold) {
    return new_datetime_ex2(y, m, d, hh, mm, ss, us, tzinfo, fold, T().datetime_);
}
Ref call_subclass_fold(ClassObject* cls, int fold, std::initializer_list<Obj> args) {   // cls(*args) or cls(*args, fold=fold)
    if (fold == 0) return invoke(Obj::of(cls), args);
    Ref f = int_from_i64(fold);
    std::vector<Obj> all(args);
    all.push_back(f.get());
    const Str* names[] = {BELLA_NAME("fold")};
    return invoke(Obj::of(cls), Args{all.data(), args.size(), names, 1});
}
Ref new_datetime_subclass_fold_ex(int year, int month, int day, int hour, int minute, int second, int usecond, Obj tzinfo, int fold,
                                  ClassObject* cls) {
    if (cls == T().datetime_) return new_datetime(year, month, day, hour, minute, second, usecond, tzinfo, fold);
    Ref y = int_from_i64(year), mo = int_from_i64(month), d = int_from_i64(day), h = int_from_i64(hour), mi = int_from_i64(minute),
        s = int_from_i64(second), us = int_from_i64(usecond);
    return call_subclass_fold(cls, fold, {y.get(), mo.get(), d.get(), h.get(), mi.get(), s.get(), us.get(), tzinfo});
}
Ref new_datetime_subclass_ex(int year, int month, int day, int hour, int minute, int second, int usecond, Obj tzinfo, ClassObject* cls) {
    return new_datetime_subclass_fold_ex(year, month, day, hour, minute, second, usecond, tzinfo, 0, cls);
}
Ref new_time_ex2(int hour, int minute, int second, int usecond, Obj tzinfo, int fold, ClassObject* type) {
    check_time_args(hour, minute, second, usecond, fold);
    check_tzinfo_subclass(tzinfo);
    Ref self = own(allocate(type));
    TimeObject* t = time_of(self.get());
    t->hashcode = -1;
    t->hour = hour;
    t->minute = minute;
    t->second = second;
    t->microsecond = usecond;
    set_tzinfo(t->tzinfo, tzinfo);
    t->fold = fold;
    return self;
}
Ref new_time(int hh, int mm, int ss, int us, Obj tzinfo, int fold) { return new_time_ex2(hh, mm, ss, us, tzinfo, fold, T().time_); }
Ref new_time_subclass_fold_ex(int hour, int minute, int second, int usecond, Obj tzinfo, int fold, ClassObject* cls) {
    if (cls == T().time_) return new_time(hour, minute, second, usecond, tzinfo, fold);
    Ref h = int_from_i64(hour), mi = int_from_i64(minute), s = int_from_i64(second), us = int_from_i64(usecond);
    return call_subclass_fold(cls, fold, {h.get(), mi.get(), s.get(), us.get(), tzinfo});
}
Ref new_delta_ex(int days, int seconds, int microseconds, bool normalize, ClassObject* type) {
    if (normalize) normalize_d_s_us(&days, &seconds, &microseconds);
    check_delta_day_range(days);
    if (days == 0 && seconds == 0 && microseconds == 0 && type == T().timedelta_ && !zero_delta().is_unset())   // look_up_delta
        return Ref::share(zero_delta());
    Ref self = own(allocate(type));
    DeltaObject* d = delta(self.get());
    d->hashcode = -1;
    d->days = days;
    d->seconds = seconds;
    d->microseconds = microseconds;
    return self;
}
Ref new_delta(int d, int s, int us, bool normalize) { return new_delta_ex(d, s, us, normalize, T().timedelta_); }
bool delta_bool_of(Obj o) {
    const DeltaObject* d = delta(o);
    return d->days != 0 || d->seconds != 0 || d->microseconds != 0;
}
std::string offset_range_message(Obj offset) {
    return "offset must be a timedelta strictly between -timedelta(hours=24) and timedelta(hours=24), not " + repr_text(offset);
}
bool offset_out_of_range(Obj offset) {
    const DeltaObject* d = delta(offset);
    return (d->days == -1 && d->seconds == 0 && d->microseconds < 1) || d->days < -1 || d->days >= 1;
}
Ref create_timezone(Obj offset, Obj name) {      // name Unset: NULL; no check of the range
    if (!utc_timezone().is_unset() && offset == tz_of(utc_timezone())->offset && name.is_unset()) return Ref::share(utc_timezone());   // look_up_timezone
    Ref self = own(allocate(T().timezone_));
    TimeZoneObject* z = tz_of(self.get());
    incref(offset);
    z->offset = offset;
    if (!name.is_unset()) {
        incref(name);
        z->name = name;
    }
    return self;
}
Ref new_timezone(Obj offset, Obj name) {
    if (name.is_unset() && !delta_bool_of(offset)) return Ref::share(utc_timezone());
    if (offset_out_of_range(offset)) raise_new("ValueError", offset_range_message(offset));
    return create_timezone(offset, name);
}

// ---- tzinfo helpers ----

Obj tzinfo_member(Obj self) {                    // get_tzinfo_member: Unset where it has none (NULL)
    if (datetime_check(self)) return dt_of(self)->tzinfo;
    if (time_check(self)) return time_of(self)->tzinfo;
    return Obj{};
}
Obj tzinfo_or_none(Obj field) { return field.is_unset() ? None() : field; }
// call_tzinfo_method: None, or a timedelta strictly within a day
Ref call_tzinfo_method(Obj tzinfo, const char* name, Obj tzinfoarg) {
    if (tzinfo == None()) return none_ref();
    Ref offset = call_method(tzinfo, intern(name), {tzinfoarg});
    if (offset.get() == None()) return offset;
    if (delta_check(offset.get())) {
        if (offset_out_of_range(offset.get())) {
            std::string message = offset_range_message(offset.get());
            offset = Ref{};
            raise_new("ValueError", message);
        }
    } else {
        std::string message = std::string("tzinfo.") + name + "() must return None or timedelta, not '" + tp_name_200(offset.get()) + "'";
        offset = Ref{};
        raise_new("TypeError", message);
    }
    return offset;
}
Ref call_utcoffset(Obj tzinfo, Obj tzinfoarg) { return call_tzinfo_method(tzinfo, "utcoffset", tzinfoarg); }
Ref call_dst(Obj tzinfo, Obj tzinfoarg) { return call_tzinfo_method(tzinfo, "dst", tzinfoarg); }
Ref call_tzname(Obj tzinfo, Obj tzinfoarg) {
    if (tzinfo == None()) return none_ref();
    Ref result = call_method(tzinfo, BELLA_NAME("tzname"), {tzinfoarg});
    if (result.get() == None()) return result;
    if (!str_check(result.get())) {
        std::string message = "tzinfo.tzname() must return None or a string, not '" + tp_name(result.get()) + "'";
        result = Ref{};
        raise_new("TypeError", message);
    }
    return result;
}
Ref append_keyword_tzinfo(Ref repr, Obj tzinfo) {   // "..., tzinfo=%R)"
    if (tzinfo == None()) return repr;
    std::string text = name_arg(repr.get())->text;
    text.pop_back();
    repr = Ref{};
    return str_new(text + ", tzinfo=" + repr_text(tzinfo) + ")");
}
Ref append_keyword_fold(Ref repr, int fold) {
    if (fold == 0) return repr;
    std::string text = name_arg(repr.get())->text;
    text.pop_back();
    return str_new(text + ", fold=" + std::to_string(fold) + ")");
}
Ref tzinfo_from_isoformat_results(int rv, int tzoffset, int tz_useconds) {
    if (rv != 1) return none_ref();
    if (tzoffset == 0 && tz_useconds == 0) return Ref::share(utc_timezone());
    Ref d = new_delta(0, tzoffset, tz_useconds, true);
    return new_timezone(d.get(), Obj{});
}

// ---- string format helpers ----

Ref format_ctime(const DateObject* date, int hours, int minutes, int seconds) {
    static const char* const day_names[] = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"};
    static const char* const month_names[] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
    int wday = weekday(date->year, date->month, date->day);
    return str_new(fmt("%s %s %2d %02d:%02d:%02d %04d", day_names[wday], month_names[date->month - 1], date->day, hours, minutes, seconds,
                       date->year));
}
Ref delta_negative_of(Obj self);
// format_utcoffset: "" for no offset, else the sign, hours and minutes, and the seconds and microseconds where there are some
std::string format_utcoffset(const char* sep, Obj tzinfo, Obj tzinfoarg) {
    Ref offset = call_utcoffset(tzinfo, tzinfoarg);
    if (offset.get() == None()) return std::string();
    char sign;
    if (delta(offset.get())->days < 0) {
        sign = '-';
        offset = delta_negative_of(offset.get());
    } else {
        sign = '+';
    }
    int microseconds = delta(offset.get())->microseconds;
    int seconds = delta(offset.get())->seconds;
    offset = Ref{};
    int minutes = divmod_int(seconds, 60, &seconds);
    int hours = divmod_int(minutes, 60, &minutes);
    if (microseconds) return fmt("%c%02d%s%02d%s%02d.%06d", sign, hours, sep, minutes, sep, seconds, microseconds);
    if (seconds) return fmt("%c%02d%s%02d%s%02d", sign, hours, sep, minutes, sep, seconds);
    return fmt("%c%02d%s%02d", sign, hours, sep, minutes);
}
bool normalize_century() {                       // the C library's %Y of the year 99: "99" (glibc) needs the year padded here
    static int cache = -1;
    if (cache < 0) {
        char year[5];
        struct tm date {};
        date.tm_year = -1801;
        date.tm_mon = 0;
        date.tm_mday = 1;
        cache = std::strftime(year, sizeof year, "%Y", &date) && std::strcmp(year, "0099") != 0;
    }
    return cache != 0;
}
Ref make_somezreplacement(Obj object, const char* sep, Obj tzinfoarg) {
    Obj tzinfo = tzinfo_member(object);
    if (tzinfo.is_unset() || tzinfo == None()) return empty_str();
    return str_new(format_utcoffset(sep, tzinfo, tzinfoarg));
}
Ref make_zreplacement(Obj object, Obj tzinfoarg) {   // make_Zreplacement: the zone's name with its % doubled
    Obj tzinfo = tzinfo_member(object);
    if (tzinfo.is_unset() || tzinfo == None()) return empty_str();
    Ref temp = call_tzname(tzinfo, tzinfoarg);
    if (temp.get() == None()) return empty_str();
    Ref pct = str_new("%"), pct2 = str_new("%%");
    Ref replaced = call_method(temp.get(), BELLA_NAME("replace"), {pct.get(), pct2.get()});
    temp = Ref{};
    if (!str_check(replaced.get())) raise_new("TypeError", "tzname.replace() did not return a string");
    return replaced;
}
Ref make_freplacement(Obj object) {
    if (time_check(object)) return str_new(fmt("%06d", time_of(object)->microsecond));
    if (datetime_check(object)) return str_new(fmt("%06d", dt_of(object)->microsecond));
    return str_new("000000");
}
Ref module_attr(const char* module, const char* name) {   // PyImport_ImportModuleAttrString
    Ref module_name = str_new(module);
    Ref m = import_module_level(module_name.get(), Obj{}, Obj{}, Obj{}, 0);
    return getattr(m.get(), intern(name));
}
std::u32string code_points_of(Obj s) {
    const Str* p = static_cast<const Str*>(s.object());
    std::u32string out;
    out.reserve(p->length);
    for (std::size_t i = 0; i < p->length; ++i) out.push_back(p->at(i));
    return out;
}
void append_utf8(std::u32string& out, const std::string& utf8) {
    Ref s = str_new(utf8);
    out += code_points_of(s.get());
}
// PySequence_GetItem(s, 0): the type's sq_item (RL-1188). A class statement's class has the slot wherever its MRO has a
// __getitem__ (update_one_slot); the built-in sequences have their own; of CPython's types a dict, a frozendict and a mappingproxy
// have a mapping's subscript alone ("... is not a sequence"), and a type with no __getitem__ neither ("... does not support
// indexing"). Another C type with a __getitem__ is one the runtime cannot yet tell, and stops by name
Ref sequence_item0(Obj s) {
    ClassObject* t = type_of(s);
    if (is_kind(s, Kind::Tuple) || is_kind(s, Kind::List) || as_str(s) != nullptr || is_kind(s, Kind::Bytes) || is_kind(s, Kind::ByteArray) ||
        is_kind(s, Kind::Range))
        return getitem(s, Obj::small(0));
    const bool statement = t->heap_type && !c_type(t);
    const Types& types_ = T();
    for (ClassObject* c : t->mro) {
        if (!c->attrs.contains(BELLA_NAME("__getitem__"))) continue;
        if (statement) return getitem(s, Obj::small(0));   // slot_sq_item
        if (c == types_.dict || c == types_.frozendict || c == types_.mappingproxy) raise_new("TypeError", tp_name_200(s) + " is not a sequence");
        throw NotImplemented("PySequence_GetItem of a '" + t->name + "' object (whether CPython's type has sq_item; the runtime cannot tell yet)");
    }
    raise_new("TypeError", "'" + tp_name_200(s) + "' object does not support indexing");
}
// wrap_strftime: %z, %:z, %Z and %f made here, the year padded where the library would not (%Y, %G, %F, %C under 1000), the rest
// time.strftime's
Ref wrap_strftime(Obj object, Obj format, Obj timetuple, Obj tzinfoarg) {
    Ref strftime = module_attr("time", "strftime");
    Ref zreplacement, colonzreplacement, zname, freplacement;
    const std::u32string f = code_points_of(format);
    const std::size_t flen = f.size();
    std::u32string out;
    std::size_t i = 0, start = 0, end = 0;
    while (i != flen) {
        std::size_t found = f.find(U'%', i);
        if (found == std::u32string::npos) break;
        i = found;
        end = i;
        i++;
        if (i == flen) break;
        char32_t ch = f[i];
        i++;
        Obj replacement;
        if (ch == U'z') {
            if (zreplacement.get().is_unset()) zreplacement = make_somezreplacement(object, "", tzinfoarg);
            replacement = zreplacement.get();
        } else if (ch == U':' && i < flen && f[i] == U'z') {
            i++;
            if (colonzreplacement.get().is_unset()) colonzreplacement = make_somezreplacement(object, ":", tzinfoarg);
            replacement = colonzreplacement.get();
        } else if (ch == U'Z') {
            if (zname.get().is_unset()) zname = make_zreplacement(object, tzinfoarg);
            replacement = zname.get();
        } else if (ch == U'f') {
            if (freplacement.get().is_unset()) freplacement = make_freplacement(object);
            replacement = freplacement.get();
        } else if (normalize_century() && (ch == U'Y' || ch == U'G' || ch == U'F' || ch == U'C')) {
            Ref item = sequence_item0(timetuple);    // PySequence_GetItem
            std::int64_t year_long = as_c_long(item.get());
            item = Ref{};
            if (year_long >= 1000) continue;     // the fast path
            if (ch == U'G') {
                Ref g = str_new("%G");
                Ref year_str = invoke(strftime.get(), {g.get(), timetuple});
                Ref year = int_from_number(year_str.get());
                year_str = Ref{};
                year_long = as_c_long(year.get());
            }
            std::string buf = fmt(ch == U'F' ? "%04ld-%%m-%%d" : "%04ld", static_cast<long>(year_long));
            if (ch == U'C') buf.resize(buf.size() - 2);
            out.append(f, start, end - start);
            start = i;
            append_utf8(out, buf);
            continue;
        } else {
            continue;
        }
        out.append(f, start, end - start);
        start = i;
        out += code_points_of(replacement);
    }
    Ref newformat;
    if (start == 0) {
        newformat = Ref::share(format);
    } else {
        out.append(f, start, flen - start);
        newformat = str_from_codepoints(out);
    }
    return invoke(strftime.get(), {newformat.get(), timetuple});
}

// ---- wrapping functions of the time module ----

Ref time_time() {
    Ref t = module_attr("time", "time");
    return invoke(t.get(), {});
}
Ref build_struct_time(int y, int m, int d, int hh, int mm, int ss, int dstflag) {
    Ref struct_time = module_attr("time", "struct_time");
    Ref items[9] = {int_from_i64(y), int_from_i64(m), int_from_i64(d), int_from_i64(hh), int_from_i64(mm), int_from_i64(ss),
                    int_from_i64(weekday(y, m, d)), int_from_i64(days_before_month(y, m) + d), int_from_i64(dstflag)};
    Ref tuple = tuple_new({items[0].get(), items[1].get(), items[2].get(), items[3].get(), items[4].get(), items[5].get(), items[6].get(),
                           items[7].get(), items[8].get()});
    return invoke(struct_time.get(), {tuple.get()});
}

// ---- miscellaneous helpers ----

Ref diff_to_bool(int diff, CmpOp op) {           // Py_RETURN_RICHCOMPARE(diff, 0, op)
    bool r = false;
    switch (op) {
        case CmpOp::Eq: r = diff == 0; break;
        case CmpOp::Ne: r = diff != 0; break;
        case CmpOp::Lt: r = diff < 0; break;
        case CmpOp::Le: r = diff <= 0; break;
        case CmpOp::Gt: r = diff > 0; break;
        case CmpOp::Ge: r = diff >= 0; break;
        default: break;
    }
    return Ref::steal(boolean(r));
}
Ref not_implemented() { return Ref::share(Obj::of(NOTIMPLEMENTED)); }

// ---- registering a type's members as the C's tables do ----

void put_method(ClassObject* c, const char* name, NativeFn fn, Binding b = Binding::Method) {
    auto* f = new Builtin(name, fn, Obj{}, b);
    f->owner = c;
    if (b == Binding::Method && cpython_attribute_kind(c, name) == "wrapper_descriptor") f->cls = T().wrapper_descriptor;
    f->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(f));
}
void put_new(ClassObject* c, NativeFn fn) {      // tp_new_wrapper: a builtin bound to the type
    auto* f = new Builtin("__new__", fn, Obj::of(c), Binding::Function);
    f->owner = c;
    f->flags |= IMMORTAL;
    c->attrs.set(BELLA_NAME("__new__"), Obj::of(f));
}
void put_getset(ClassObject* c, const char* name, Ref (*get)(Obj)) { c->attrs.set(intern(name), Obj::of(new GetSet(name, c, get, nullptr))); }
void put_value(ClassObject* c, const char* name, Ref v) { c->attrs.set(intern(name), v.release()); }
Args past_first(Args a) { return Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw}; }
// _PyObject_FunctionStr of a builtin bound to a class (meth_get__qualname__): the class's __qualname__, a dot, the name. A class
// method's argument errors name the class it was called on, a subclass included (RL-1192); made on the error path alone
std::string bound_qualname(Obj cls, const char* name) {
    Ref qualname = getattr(cls, BELLA_NAME("__qualname__"));
    return str_text(qualname.get()) + "." + name;
}
void class_noargs(Obj cls, Args a, const char* name) {   // METH_NOARGS|METH_CLASS
    if (a.npos != 0 || a.nkw != 0) noargs(a, bound_qualname(cls, name));
}
void class_onearg(Obj cls, Args a, const char* name) {   // METH_O|METH_CLASS
    if (a.npos != 1 || a.nkw != 0) onearg(a, bound_qualname(cls, name));
}
// the clinic's parser: the arguments by place, Unset where one was not given; the positional fast path is the parser's own
// answer for a call it accepts without a keyword
std::vector<Obj> clinic_args(const char* fname, std::initializer_list<const char*> names, int posonly, int minpos, int maxpos, Args a,
                             Ref& keep) {
    std::vector<Obj> out(names.size(), Obj{});
    if (a.nkw == 0 && a.npos >= static_cast<std::size_t>(minpos) && a.npos <= static_cast<std::size_t>(maxpos)) {
        for (std::size_t i = 0; i < a.npos; ++i) out[i] = a.pos(i);
        return out;
    }
    keep = clinic_unpack(fname, names, posonly, minpos, maxpos, a);
    const auto& items = static_cast<List*>(keep.get().object())->items;
    for (std::size_t i = 0; i < out.size() && i < items.size(); ++i) out[i] = items[i] == absent() ? Obj{} : items[i];
    return out;
}
std::string bad_type_name(Obj v) {               // _PyArg_BadArgument's %.50s, "None" for None
    if (v == None()) return "None";
    std::string n = tp_name(v);
    return n.size() > 50 ? n.substr(0, 50) : n;
}
const Str* unicode_arg(Obj v, const std::string& fname, const std::string& which) {   // the clinic's "unicode": a str
    if (!is_subclass(type_of(v), T().str)) raise_new("TypeError", fname + "() " + which + " must be str, not " + bad_type_name(v));
    return static_cast<const Str*>(v.object());
}
[[noreturn]] void raise_from_errno() {           // PyErr_SetFromErrno(PyExc_OSError)
    int e = errno;
    Ref code = int_from_i64(e), text = str_new(std::strerror(e));
    Ref exc = invoke(Obj::of(exception_class("OSError")), {code.get(), text.get()});
    raise(exc.get());
}


// ---- _PyTime's conversions (Python/pytime.c) ----

enum class Round { Floor, Ceiling, HalfEven, Up };
double pytime_round(double x, Round round) {
    volatile double d = x;
    if (round == Round::HalfEven) {
        double rounded = std::round(d);
        if (std::fabs(d - rounded) == 0.5) rounded = 2.0 * std::round(d / 2.0);
        d = rounded;
    } else if (round == Round::Ceiling) {
        d = std::ceil(d);
    } else if (round == Round::Floor) {
        d = std::floor(d);
    } else {
        d = d >= 0.0 ? std::ceil(d) : std::floor(d);
    }
    return d;
}
[[noreturn]] void time_t_overflow() { raise_new("OverflowError", "timestamp out of range for platform time_t"); }
bool index_check(Obj v) { return is_int(v) || !type_lookup(type_of(v), BELLA_NAME("__index__")).is_unset(); }   // PyIndex_Check: nb_index
time_t long_as_time_t(Obj obj) {                 // _PyLong_AsTime_t: PyLong_AsLongLong, any OverflowError reworded (RL-1187)
    std::int64_t out = 0;
    bool overflow = false;
    try {
        Ref i = is_int(obj) ? Ref::share(obj) : int_index_of(obj);
        overflow = !int_fits_i64(i.get(), out);
    } catch (PyError& e) {                       // __index__'s own OverflowError too; the new error is set outside the handler
        if (!exception_matches(e.exc.get(), Obj::of(exception_class("OverflowError")))) rethrow(e);
        overflow = true;
    }
    if (overflow) time_t_overflow();
    return static_cast<time_t>(out);
}
time_t object_to_time_t(Obj obj, Round round) {  // _PyTime_ObjectToTime_t
    if (index_check(obj)) return long_as_time_t(obj);
    volatile double d = float_as_double(obj);
    if (std::isnan(d)) raise_new("ValueError", "Invalid value NaN (not a number)");
    d = pytime_round(d, round);
    double intpart;
    (void)std::modf(d, &intpart);
    constexpr double time_t_min = static_cast<double>(INT64_MIN);
    if (!(time_t_min <= intpart && intpart < -time_t_min)) time_t_overflow();
    return static_cast<time_t>(intpart);
}
void object_to_timeval(Obj obj, time_t* sec, long* usec, Round round) {   // _PyTime_ObjectToTimeval: pytime_object_to_denominator
    if (index_check(obj)) {
        *sec = long_as_time_t(obj);
        *usec = 0;
        return;
    }
    double d = float_as_double(obj);
    if (std::isnan(d)) raise_new("ValueError", "Invalid value NaN (not a number)");
    const double denominator = 1e6;
    double intpart;
    volatile double floatpart = std::modf(d, &intpart);
    floatpart *= denominator;
    floatpart = pytime_round(floatpart, round);
    if (floatpart >= denominator) {
        floatpart -= denominator;
        intpart += 1.0;
    } else if (floatpart < 0) {
        floatpart += denominator;
        intpart -= 1.0;
    }
    constexpr double time_t_min = static_cast<double>(INT64_MIN);
    if (!(time_t_min <= intpart && intpart < -time_t_min)) time_t_overflow();
    *sec = static_cast<time_t>(intpart);
    *usec = static_cast<long>(floatpart);
}
void pytime_localtime(time_t t, struct tm* tm) { // _PyTime_localtime
    errno = 0;
    if (localtime_r(&t, tm) == nullptr) {
        if (errno == 0) errno = EINVAL;
        raise_from_errno();
    }
}
void pytime_gmtime(time_t t, struct tm* tm) {    // _PyTime_gmtime
    if (gmtime_r(&t, tm) == nullptr) {
        if (errno == 0) errno = EINVAL;
        raise_from_errno();
    }
}

// ==== timedelta (PyDateTime_Delta) ====

Ref sec_per_day() { return int_from_i64(24 * 3600); }
Ref us_per_second() { return int_from_i64(1000000); }
Ref delta_to_microseconds(Obj self) {            // the C's PyNumber_* on exact ints: the same values
    const DeltaObject* d = delta(self);
    Ref x1 = int_from_i64(d->days);
    Ref x2 = binary(BinOp::Mul, x1.get(), sec_per_day().get());
    x1 = int_from_i64(d->seconds);
    Ref x3 = binary(BinOp::Add, x1.get(), x2.get());
    x1 = binary(BinOp::Mul, x3.get(), us_per_second().get());
    x2 = int_from_i64(d->microseconds);
    return binary(BinOp::Add, x1.get(), x2.get());
}
Ref checked_divmod(Obj a, Obj b) {
    Ref result = number_divmod(a, b);
    if (!is_kind(result.get(), Kind::Tuple))
        raise_new("TypeError", "divmod() returned non-tuple (type " + tp_name_200(result.get()) + ")");
    std::size_t n = static_cast<Tuple*>(result.get().object())->items.size();
    if (n != 2) raise_new("TypeError", "divmod() returned a tuple of size " + std::to_string(n));
    return result;
}
Obj item(const Ref& tuple, std::size_t i) { return static_cast<Tuple*>(tuple.get().object())->items[i]; }
Ref microseconds_to_delta_ex(Obj pyus, ClassObject* type) {
    Ref num;                                     // declared first: the C's Done: lets go of the tuple, then num
    Ref tuple = checked_divmod(pyus, us_per_second().get());
    int us = as_c_int(item(tuple, 1));
    if (!(0 <= us && us < 1000000)) raise_new("TypeError", "divmod() returned a value out of range");
    num = Ref::share(item(tuple, 0));            // leftover seconds
    tuple = Ref{};                               // Py_DECREF(tuple) before the next divmod (RL-1191)
    tuple = checked_divmod(num.get(), sec_per_day().get());
    num = Ref{};
    int s = as_c_int(item(tuple, 1));
    if (!(0 <= s && s < 24 * 3600)) raise_new("TypeError", "divmod() returned a value out of range");
    num = Ref::share(item(tuple, 0));            // leftover days
    int d = as_c_int(num.get());
    return new_delta_ex(d, s, us, false, type);
}
Ref microseconds_to_delta(Obj pyus) { return microseconds_to_delta_ex(pyus, T().timedelta_); }
Ref multiply_int_timedelta(Obj intobj, Obj d) {
    Ref pyus_in = delta_to_microseconds(d);
    Ref pyus_out = binary(BinOp::Mul, intobj, pyus_in.get());
    pyus_in = Ref{};
    return microseconds_to_delta(pyus_out.get());
}
Ref float_as_integer_ratio(Obj floatobj) {       // get_float_as_integer_ratio
    Ref ratio = call_method(floatobj, BELLA_NAME("as_integer_ratio"));
    if (!is_kind(ratio.get(), Kind::Tuple))
        raise_new("TypeError", "unexpected return type from as_integer_ratio(): expected tuple, not '" + tp_name_200(ratio.get()) + "'");
    if (static_cast<Tuple*>(ratio.get().object())->items.size() != 2) raise_new("ValueError", "as_integer_ratio() must return a 2-tuple");
    return ratio;
}
Ref multiply_truedivide_timedelta_float(Obj d, Obj floatobj, int op) {
    Ref pyus_in = delta_to_microseconds(d);
    Ref ratio = float_as_integer_ratio(floatobj);
    Ref temp = binary(BinOp::Mul, pyus_in.get(), item(ratio, static_cast<std::size_t>(op)));
    pyus_in = Ref{};
    Ref pyus_out = divide_nearest(temp.get(), item(ratio, static_cast<std::size_t>(!op)));
    temp = Ref{};
    return microseconds_to_delta(pyus_out.get());
}
Ref divide_timedelta_int(Obj d, Obj intobj) {
    Ref pyus_in = delta_to_microseconds(d);
    Ref pyus_out = binary(BinOp::FloorDiv, pyus_in.get(), intobj);
    pyus_in = Ref{};
    return microseconds_to_delta(pyus_out.get());
}
Ref divide_timedelta_timedelta(Obj left, Obj right) {
    Ref l = delta_to_microseconds(left);
    Ref r = delta_to_microseconds(right);
    return binary(BinOp::FloorDiv, l.get(), r.get());
}
Ref truedivide_timedelta_timedelta(Obj left, Obj right) {
    Ref l = delta_to_microseconds(left);
    Ref r = delta_to_microseconds(right);
    return binary(BinOp::TrueDiv, l.get(), r.get());
}
Ref truedivide_timedelta_int(Obj d, Obj i) {
    Ref pyus_in = delta_to_microseconds(d);
    Ref pyus_out = divide_nearest(pyus_in.get(), i);
    pyus_in = Ref{};
    return microseconds_to_delta(pyus_out.get());
}
Ref delta_add(Obj left, Obj right) {
    if (delta_check(left) && delta_check(right)) {
        const DeltaObject *l = delta(left), *r = delta(right);
        return new_delta(l->days + r->days, l->seconds + r->seconds, l->microseconds + r->microseconds, true);
    }
    return not_implemented();
}
Ref delta_negative_of(Obj self) {
    const DeltaObject* d = delta(self);
    return new_delta(-d->days, -d->seconds, -d->microseconds, true);
}
Ref delta_positive_of(Obj self) {
    const DeltaObject* d = delta(self);
    return new_delta(d->days, d->seconds, d->microseconds, false);
}
Ref delta_abs_of(Obj self) { return delta(self)->days < 0 ? delta_negative_of(self) : delta_positive_of(self); }
Ref delta_subtract(Obj left, Obj right) {
    if (delta_check(left) && delta_check(right)) {
        const DeltaObject *l = delta(left), *r = delta(right);
        return new_delta(l->days - r->days, l->seconds - r->seconds, l->microseconds - r->microseconds, true);
    }
    return not_implemented();
}
int delta_cmp(Obj self, Obj other) {
    const DeltaObject *a = delta(self), *b = delta(other);
    int diff = a->days - b->days;
    if (diff == 0) {
        diff = a->seconds - b->seconds;
        if (diff == 0) diff = a->microseconds - b->microseconds;
    }
    return diff;
}
Ref delta_richcompare(Obj self, Obj other, CmpOp op) {
    if (delta_check(other)) return diff_to_bool(delta_cmp(self, other), op);
    return not_implemented();
}
Ref delta_getstate(Obj self) {
    const DeltaObject* d = delta(self);
    Ref a = int_from_i64(d->days), b = int_from_i64(d->seconds), c = int_from_i64(d->microseconds);
    return tuple_new({a.get(), b.get(), c.get()});
}
std::int64_t delta_hash(Obj self) {
    DeltaObject* d = delta(self);
    if (d->hashcode == -1) {
        Ref temp = delta_getstate(self);
        d->hashcode = hash_of(temp.get());
    }
    return d->hashcode;
}
Ref delta_multiply(Obj left, Obj right) {
    if (delta_check(left)) {
        if (is_int(right)) return multiply_int_timedelta(right, left);
        if (is_float(right)) return multiply_truedivide_timedelta_float(left, right, 0);
    } else if (is_int(left)) {
        return multiply_int_timedelta(left, right);
    } else if (is_float(left)) {
        return multiply_truedivide_timedelta_float(right, left, 0);
    }
    return not_implemented();
}
Ref delta_divide(Obj left, Obj right) {          // nb_floor_divide
    if (delta_check(left)) {
        if (is_int(right)) return divide_timedelta_int(left, right);
        if (delta_check(right)) return divide_timedelta_timedelta(left, right);
    }
    return not_implemented();
}
Ref delta_truedivide(Obj left, Obj right) {
    if (delta_check(left)) {
        if (delta_check(right)) return truedivide_timedelta_timedelta(left, right);
        if (is_float(right)) return multiply_truedivide_timedelta_float(left, right, 1);
        if (is_int(right)) return truedivide_timedelta_int(left, right);
    }
    return not_implemented();
}
Ref delta_remainder(Obj left, Obj right) {
    if (!delta_check(left) || !delta_check(right)) return not_implemented();
    Ref l = delta_to_microseconds(left);
    Ref r = delta_to_microseconds(right);
    Ref rem = binary(BinOp::Mod, l.get(), r.get());
    l = Ref{};
    r = Ref{};
    return microseconds_to_delta(rem.get());
}
Ref delta_divmod(Obj left, Obj right) {
    if (!delta_check(left) || !delta_check(right)) return not_implemented();
    Ref l = delta_to_microseconds(left);
    Ref r = delta_to_microseconds(right);
    Ref dm = checked_divmod(l.get(), r.get());
    l = Ref{};
    r = Ref{};
    Ref d = microseconds_to_delta(item(dm, 1));
    return tuple_new({item(dm, 0), d.get()});
}
// accum: sofar + num * factor, a float's fraction of a unit added to `leftover`
Ref accum(const char* tag, Obj sofar, Obj num, Obj factor, double* leftover) {
    if (is_int(num)) {
        Ref prod = binary(BinOp::Mul, num, factor);
        return binary(BinOp::Add, sofar, prod.get());
    }
    if (is_float(num)) {
        double dnum = float_as_double(num);
        double intpart;
        double fracpart = std::modf(dnum, &intpart);
        Ref x = int_from_double(intpart);
        Ref prod = binary(BinOp::Mul, x.get(), factor);
        x = Ref{};
        Ref sum = binary(BinOp::Add, sofar, prod.get());
        prod = Ref{};
        if (fracpart == 0.0) return sum;
        dnum = int_as_double(factor);
        dnum *= fracpart;
        fracpart = std::modf(dnum, &intpart);
        x = int_from_double(intpart);
        Ref y = binary(BinOp::Add, sum.get(), x.get());
        *leftover += fracpart;
        return y;
    }
    raise_new("TypeError", std::string("unsupported type for timedelta ") + tag + " component: " + tp_name(num));
}
Ref delta_new(Obj, Args a) {                     // delta_new: the clinic's parser, then delta_new_impl
    ClassObject* type = new_wrapper_class(a, T().timedelta_);
    Ref keep;
    auto v = clinic_args("timedelta", {"days", "seconds", "microseconds", "milliseconds", "minutes", "hours", "weeks"}, 0, 0, 7,
                         past_first(a), keep);
    Obj days = v[0], seconds = v[1], microseconds = v[2], milliseconds = v[3], minutes = v[4], hours = v[5], weeks = v[6];
    Ref x = int_from_i64(0);                      // the running sum of microseconds
    double leftover_us = 0.0;
    auto step = [&](const char* tag, Obj num, std::int64_t factor) {
        if (num.is_unset()) return;
        Ref f = int_from_i64(factor);
        x = accum(tag, x.get(), num, f.get(), &leftover_us);
    };
    step("microseconds", microseconds, 1);
    step("milliseconds", milliseconds, 1000);
    step("seconds", seconds, 1000000);
    step("minutes", minutes, 60000000);
    step("hours", hours, 3600000000LL);
    step("days", days, 86400000000LL);
    step("weeks", weeks, 604800000000LL);
    if (leftover_us != 0.0) {
        double whole_us = std::round(leftover_us);
        if (std::fabs(whole_us - leftover_us) == 0.5) {
            Ref temp = binary(BinOp::And, x.get(), Obj::small(1));   // x & 1
            int x_is_odd = truth(temp.get()) ? 1 : 0;
            whole_us = 2.0 * std::round((leftover_us + x_is_odd) * 0.5) - x_is_odd;
        }
        Ref temp = int_from_i64(static_cast<long>(whole_us));
        Ref y = binary(BinOp::Add, x.get(), temp.get());
        temp = Ref{};                            // the C lets go of temp, then of the old sum
        x = std::move(y);
    }
    return microseconds_to_delta_ex(x.get(), type);
}
Ref delta_repr_of(Obj self) {
    const DeltaObject* d = delta(self);
    std::string args;
    const char* sep = "";
    if (d->days != 0) {
        args = fmt("days=%d", d->days);
        sep = ", ";
    }
    if (d->seconds != 0) {
        args += fmt("%sseconds=%d", sep, d->seconds);
        sep = ", ";
    }
    if (d->microseconds != 0) args += fmt("%smicroseconds=%d", sep, d->microseconds);
    if (args.empty()) args = "0";
    return str_new(tp_name(self) + "(" + args + ")");
}
Ref delta_str_of(Obj self) {
    const DeltaObject* d = delta(self);
    int us = d->microseconds;
    int seconds = d->seconds;
    int minutes = divmod_int(seconds, 60, &seconds);
    int hours = divmod_int(minutes, 60, &minutes);
    int days = d->days;
    if (days) {
        const char* plural = (days == 1 || days == -1) ? "" : "s";
        if (us) return str_new(fmt("%d day%s, %d:%02d:%02d.%06d", days, plural, hours, minutes, seconds, us));
        return str_new(fmt("%d day%s, %d:%02d:%02d", days, plural, hours, minutes, seconds));
    }
    if (us) return str_new(fmt("%d:%02d:%02d.%06d", hours, minutes, seconds, us));
    return str_new(fmt("%d:%02d:%02d", hours, minutes, seconds));
}
Ref delta_total_seconds(Obj self, Args a) {
    noargs(a, "timedelta.total_seconds");
    Ref total_microseconds = delta_to_microseconds(self);
    return binary(BinOp::TrueDiv, total_microseconds.get(), us_per_second().get());
}
Ref delta_reduce(Obj self, Args a) {
    noargs(a, "timedelta.__reduce__");
    Ref state = delta_getstate(self);
    return tuple_new({Obj::of(type_of(self)), state.get()});
}
Ref delta_days(Obj self) { return int_from_i64(delta(self)->days); }
Ref delta_seconds(Obj self) { return int_from_i64(delta(self)->seconds); }
Ref delta_microseconds(Obj self) { return int_from_i64(delta(self)->microseconds); }

// ==== date (PyDateTime_Date) ====

// the C's data[] of a date, a time and a datetime: the bytes its hash, its order and its pickled state are made of
std::array<unsigned char, 4> date_data(const DateObject* d) {
    return {static_cast<unsigned char>((d->year & 0xff00) >> 8), static_cast<unsigned char>(d->year & 0xff),
            static_cast<unsigned char>(d->month), static_cast<unsigned char>(d->day)};
}
std::array<unsigned char, 6> time_data(const TimeObject* t) {
    return {static_cast<unsigned char>(t->hour), static_cast<unsigned char>(t->minute), static_cast<unsigned char>(t->second),
            static_cast<unsigned char>((t->microsecond & 0xff0000) >> 16), static_cast<unsigned char>((t->microsecond & 0xff00) >> 8),
            static_cast<unsigned char>(t->microsecond & 0xff)};
}
std::array<unsigned char, 10> datetime_data(const DateTimeObject* d) {
    return {static_cast<unsigned char>((d->year & 0xff00) >> 8), static_cast<unsigned char>(d->year & 0xff),
            static_cast<unsigned char>(d->month), static_cast<unsigned char>(d->day), static_cast<unsigned char>(d->hour),
            static_cast<unsigned char>(d->minute), static_cast<unsigned char>(d->second),
            static_cast<unsigned char>((d->microsecond & 0xff0000) >> 16), static_cast<unsigned char>((d->microsecond & 0xff00) >> 8),
            static_cast<unsigned char>(d->microsecond & 0xff)};
}
template <std::size_t N>
int memcmp_data(const std::array<unsigned char, N>& a, const std::array<unsigned char, N>& b) { return std::memcmp(a.data(), b.data(), N); }
template <std::size_t N>
std::string data_bytes(const std::array<unsigned char, N>& a) { return std::string(reinterpret_cast<const char*>(a.data()), N); }

bool month_is_sane(unsigned int m) { return m - 1 < 12; }   // MONTH_IS_SANE
// a pickle's str state as its latin-1 bytes (PyUnicode_AsLatin1String), the C's ValueError where a code point is past 255
std::string latin1_state(Obj state, const char* what) {
    const Str* s = static_cast<const Str*>(state.object());
    std::string out;
    for (std::size_t i = 0; i < s->length; ++i) {
        char32_t c = s->at(i);
        if (c > 0xff)
            raise_new("ValueError", std::string("Failed to encode latin1 string when unpickling a ") + what +
                                        " object. pickle.load(data, encoding='latin1') is assumed.");
        out.push_back(static_cast<char>(c));
    }
    return out;
}
Ref date_from_pickle(ClassObject* type, const std::string& data) {
    Ref self = own(allocate(type));
    DateObject* me = date_of(self.get());
    const auto* p = reinterpret_cast<const unsigned char*>(data.data());
    me->year = (p[0] << 8) | p[1];
    me->month = p[2];
    me->day = p[3];
    me->hashcode = -1;
    return self;
}
Ref date_new(Obj, Args a) {                      // date_new: a pickle's state, else the clinic's datetime_date
    ClassObject* type = new_wrapper_class(a, T().date_);
    Args rest = past_first(a);
    if (rest.npos == 1) {                        // PyTuple_GET_SIZE(args) == 1, whatever the keywords
        Obj state = rest.pos(0);
        if (is_kind(state, Kind::Bytes)) {
            const std::string& b = bytes_data(state);
            if (b.size() == 4 && month_is_sane(static_cast<unsigned char>(b[2]))) return date_from_pickle(type, b);
        } else if (str_check(state)) {
            const Str* s = static_cast<const Str*>(state.object());
            if (s->length == 4 && month_is_sane(s->at(2))) return date_from_pickle(type, latin1_state(state, "date"));
        }
    }
    Ref keep;
    auto v = clinic_args("date", {"year", "month", "day"}, 0, 3, 3, rest, keep);
    int year = as_c_int(v[0]), month = as_c_int(v[1]), day = as_c_int(v[2]);
    return new_date_ex(year, month, day, type);
}
ClassObject* as_type(Obj cls) { return static_cast<ClassObject*>(cls.object()); }
Ref date_fromtimestamp(ClassObject* cls, Obj obj) {
    time_t t = object_to_time_t(obj, Round::Floor);
    struct tm tm {};
    pytime_localtime(t, &tm);
    return new_date_subclass_ex(tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, cls);
}
Ref date_today(Obj cls, Args a) {
    class_noargs(cls, a, "today");
    ClassObject* type = as_type(cls);
    if (type == T().date_) {
        time_t t;
        std::time(&t);
        struct tm tm {};
        pytime_localtime(t, &tm);
        return new_date_ex(tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, type);
    }
    Ref time = time_time();
    return call_method(cls, BELLA_NAME("fromtimestamp"), {time.get()});
}
Ref date_fromtimestamp_m(Obj cls, Args a) {
    class_onearg(cls, a, "fromtimestamp");
    return date_fromtimestamp(as_type(cls), a.pos(0));
}
Ref date_fromordinal(Obj cls, Args a) {
    class_onearg(cls, a, "fromordinal");
    int ordinal = as_c_int(a.pos(0));
    if (ordinal < 1) raise_new("ValueError", "ordinal must be >= 1");
    int year, month, day;
    ord_to_ymd(ordinal, &year, &month, &day);
    return new_date_subclass_ex(year, month, day, as_type(cls));
}
// PyUnicode_AsUTF8AndSize: the str's UTF-8, or none where it has a lone surrogate (which the C cannot encode)
std::optional<std::string> utf8_of(Obj s) {
    const Str* p = static_cast<const Str*>(s.object());
    for (std::size_t i = 0; i < p->length; ++i)
        if (char32_t c = p->at(i); c >= 0xd800 && c <= 0xdfff) return std::nullopt;
    return p->text;
}
[[noreturn]] void invalid_isoformat(Obj string) { raise_new("ValueError", "Invalid isoformat string: " + repr_text(string)); }
Ref date_fromisoformat(Obj cls, Args a) {
    class_onearg(cls, a, "fromisoformat");
    Obj string = a.pos(0);
    unicode_arg(string, "fromisoformat", "argument");
    auto text = utf8_of(string);
    if (!text) invalid_isoformat(string);
    std::size_t len = text->size();
    int year = 0, month = 0, day = 0;
    int rv = (len == 7 || len == 8 || len == 10) ? parse_isoformat_date(text->c_str(), len, &year, &month, &day) : -1;
    if (rv < 0) invalid_isoformat(string);
    return new_date_subclass_ex(year, month, day, as_type(cls));
}
Ref date_fromisocalendar(Obj cls, Args a) {
    Ref keep;
    auto v = clinic_args("fromisocalendar", {"year", "week", "day"}, 0, 3, 3, a, keep);
    int year = as_c_int(v[0]), week = as_c_int(v[1]), day = as_c_int(v[2]);
    int month;
    int rv = iso_to_ymd(year, week, day, &year, &month, &day);
    if (rv == -4) raise_new("ValueError", fmt("year must be in %d..%d, not %d", MINYEAR, MAXYEAR, year));
    if (rv == -2) raise_new("ValueError", fmt("Invalid week: %d", week));
    if (rv == -3) raise_new("ValueError", fmt("Invalid weekday: %d (range is [1, 7])", day));
    return new_date_subclass_ex(year, month, day, as_type(cls));
}
// the strptime of a type: _strptime's function for it, given the type, the string and the format (METH_FASTCALL, two str)
Ref strptime_for(Obj cls, Args a, const char* function) {
    if (a.nkw != 0) raise_new("TypeError", bound_qualname(cls, "strptime") + "() takes no keyword arguments");   // the call's own check
    if (a.npos != 2) raise_new("TypeError", "strptime expected 2 arguments, got " + std::to_string(a.npos));
    unicode_arg(a.pos(0), "strptime", "argument 1");
    unicode_arg(a.pos(1), "strptime", "argument 2");
    Ref name = str_new("_strptime");
    Ref module = import_module_level(name.get(), Obj{}, Obj{}, Obj{}, 0);   // PyImport_Import
    Ref fn = getattr(module.get(), intern(function));   // PyObject_CallMethodObjArgs
    return invoke(fn.get(), {cls, a.pos(0), a.pos(1)});
}
Ref date_strptime(Obj cls, Args a) { return strptime_for(cls, a, "_strptime_datetime_date"); }
Ref add_date_timedelta(Obj date, Obj d, bool negate) {
    const DateObject* dd = date_of(date);
    int year = dd->year, month = dd->month;
    int deltadays = delta(d)->days;
    int day = dd->day + (negate ? -deltadays : deltadays);
    normalize_date(&year, &month, &day);
    return new_date_subclass_ex(year, month, day, type_of(date));
}
Ref date_add(Obj left, Obj right) {
    if (datetime_check(left) || datetime_check(right)) return not_implemented();
    if (date_check(left)) {
        if (delta_check(right)) return add_date_timedelta(left, right, false);
    } else if (delta_check(left)) {
        return add_date_timedelta(right, left, false);
    }
    return not_implemented();
}
Ref date_subtract(Obj left, Obj right) {
    if (datetime_check(left) || datetime_check(right)) return not_implemented();
    if (date_check(left)) {
        if (date_check(right)) {
            const DateObject *l = date_of(left), *r = date_of(right);
            return new_delta(ymd_to_ord(l->year, l->month, l->day) - ymd_to_ord(r->year, r->month, r->day), 0, 0, false);
        }
        if (delta_check(right)) return add_date_timedelta(left, right, true);
    }
    return not_implemented();
}
Ref date_repr_of(Obj self) {
    const DateObject* d = date_of(self);
    return str_new(tp_name(self) + fmt("(%d, %d, %d)", d->year, d->month, d->day));
}
Ref date_isoformat(Obj self, Args a) {
    noargs(a, "date.isoformat");
    const DateObject* d = date_of(self);
    return str_new(fmt("%04d-%02d-%02d", d->year, d->month, d->day));
}
Ref date_str_of(Obj self) { return call_method(self, BELLA_NAME("isoformat")); }
Ref date_ctime(Obj self, Args a) {
    noargs(a, "date.ctime");
    return format_ctime(date_of(self), 0, 0, 0);
}
Ref date_strftime(Obj self, Args a) {
    Ref keep;
    auto v = clinic_args("strftime", {"format"}, 0, 1, 1, a, keep);
    unicode_arg(v[0], "strftime", "argument 'format'");
    Ref tuple = call_method(self, BELLA_NAME("timetuple"));
    return wrap_strftime(self, v[0], tuple.get(), self);
}
Ref format_dunder(Obj self, Args a, const char* qualname) {   // date.__format__ and time.__format__
    onearg(a, qualname);
    Obj format = a.pos(0);
    unicode_arg(format, "__format__", "argument");
    if (static_cast<const Str*>(format.object())->length == 0) return str_of(self);
    return call_method(self, BELLA_NAME("strftime"), {format});
}
Ref date_format(Obj self, Args a) { return format_dunder(self, a, "date.__format__"); }
Ref date_isoweekday(Obj self, Args a) {
    noargs(a, "date.isoweekday");
    const DateObject* d = date_of(self);
    return int_from_i64(weekday(d->year, d->month, d->day) + 1);
}
Ref iso_calendar_date_new_impl(ClassObject* type, int year, int week, int wday) {
    auto* made = new TupleInstance(type);
    Ref self = own(made);
    for (int v : {year, week, wday}) made->items.push_back(int_from_i64(v).release());
    return self;
}
Ref iso_calendar_date_new(Obj, Args a) {
    ClassObject* type = new_wrapper_class(a, T().isocalendar_date_);
    Ref keep;
    auto v = clinic_args("IsoCalendarDate", {"year", "week", "weekday"}, 0, 3, 3, past_first(a), keep);
    int year = as_c_int(v[0]), week = as_c_int(v[1]), wday = as_c_int(v[2]);
    return iso_calendar_date_new_impl(type, year, week, wday);
}
Obj tuple_item(Obj self, std::size_t i) {        // PyTuple_GetItem: an IsoCalendarDate made by tuple.__new__ may be shorter
    const auto& items = static_cast<Tuple*>(self.object())->items;
    if (i >= items.size()) raise_new("IndexError", "tuple index out of range");
    return items[i];
}
Ref iso_calendar_date_repr(Obj self, Args a) {
    wrapper_args(a, "__repr__", 0);
    Obj year = tuple_item(self, 0), week = tuple_item(self, 1), wday = tuple_item(self, 2);
    std::string name = tp_name(self);
    if (name.size() > 200) name = name.substr(0, 200);
    std::string y = str_text(year);              // the C's %S arguments in order (RL-1190)
    std::string w = str_text(week);
    std::string d = str_text(wday);
    return str_new(name + "(year=" + y + ", week=" + w + ", weekday=" + d + ")");
}
Ref iso_calendar_date_reduce(Obj self, Args a) {
    noargs(a, "IsoCalendarDate.__reduce__");
    const auto& items = static_cast<Tuple*>(self.object())->items;
    Ref fields = tuple_new({items.at(0), items.at(1), items.at(2)});
    Ref args = tuple_new({fields.get()});
    return tuple_new({Obj::of(T().tuple), args.get()});
}
Ref iso_calendar_date_year(Obj self) { return Ref::share(tuple_item(self, 0)); }
Ref iso_calendar_date_week(Obj self) { return Ref::share(tuple_item(self, 1)); }
Ref iso_calendar_date_weekday(Obj self) { return Ref::share(tuple_item(self, 2)); }
Ref date_isocalendar(Obj self, Args a) {
    noargs(a, "date.isocalendar");
    const DateObject* d = date_of(self);
    int year = d->year;
    int week1_monday = iso_week1_monday(year);
    int today = ymd_to_ord(year, d->month, d->day);
    int day;
    int week = divmod_int(today - week1_monday, 7, &day);
    if (week < 0) {
        --year;
        week1_monday = iso_week1_monday(year);
        week = divmod_int(today - week1_monday, 7, &day);
    } else if (week >= 52 && today >= iso_week1_monday(year + 1)) {
        ++year;
        week = 0;
    }
    return iso_calendar_date_new_impl(T().isocalendar_date_, year, week + 1, day + 1);
}
Ref date_richcompare(Obj self, Obj other, CmpOp op) {
    if (date_check(other) && !datetime_check(other))
        return diff_to_bool(memcmp_data(date_data(date_of(self)), date_data(date_of(other))), op);
    return not_implemented();
}
Ref date_timetuple(Obj self, Args a) {
    noargs(a, "date.timetuple");
    const DateObject* d = date_of(self);
    return build_struct_time(d->year, d->month, d->day, 0, 0, 0, -1);
}
int field_or(Obj given, int unchanged) { return given.is_unset() ? unchanged : as_c_int(given); }
Ref date_replace(Obj self, Args a) {
    Ref keep;
    auto v = clinic_args("replace", {"year", "month", "day"}, 0, 0, 3, a, keep);
    const DateObject* d = date_of(self);
    int year = field_or(v[0], d->year);
    int month = field_or(v[1], d->month);
    int day = field_or(v[2], d->day);
    return new_date_subclass_ex(year, month, day, type_of(self));
}
std::int64_t date_hash(Obj self) {
    DateObject* d = date_of(self);
    if (d->hashcode == -1) {
        auto data = date_data(d);
        d->hashcode = buffer_hash(data.data(), data.size());
    }
    return d->hashcode;
}
Ref date_toordinal(Obj self, Args a) {
    noargs(a, "date.toordinal");
    const DateObject* d = date_of(self);
    return int_from_i64(ymd_to_ord(d->year, d->month, d->day));
}
Ref date_weekday(Obj self, Args a) {
    noargs(a, "date.weekday");
    const DateObject* d = date_of(self);
    return int_from_i64(weekday(d->year, d->month, d->day));
}
Ref date_reduce(Obj self, Args a) {
    noargs(a, "date.__reduce__");
    Ref field = bytes_new(data_bytes(date_data(date_of(self))));
    Ref state = tuple_new({field.get()});
    return tuple_new({Obj::of(type_of(self)), state.get()});
}
Ref date_year(Obj self) { return int_from_i64(date_of(self)->year); }
Ref date_month(Obj self) { return int_from_i64(date_of(self)->month); }
Ref date_day(Obj self) { return int_from_i64(date_of(self)->day); }

// ==== tzinfo (PyDateTime_TZInfo) ====

Ref tzinfo_nogo(const char* methodname) { raise_new("NotImplementedError", std::string("a tzinfo subclass must implement ") + methodname + "()"); }
Ref tzinfo_tzname(Obj, Args a) {
    onearg(a, "tzinfo.tzname");
    return tzinfo_nogo("tzname");
}
Ref tzinfo_utcoffset(Obj, Args a) {
    onearg(a, "tzinfo.utcoffset");
    return tzinfo_nogo("utcoffset");
}
Ref tzinfo_dst(Obj, Args a) {
    onearg(a, "tzinfo.dst");
    return tzinfo_nogo("dst");
}
Ref add_datetime_timedelta(Obj date, Obj d, int factor);
Ref datetime_utcoffset_of(Obj self);
Ref datetime_dst_of(Obj self);
Ref tzinfo_fromutc(Obj self, Args a) {
    onearg(a, "tzinfo.fromutc");
    Obj dt = a.pos(0);
    if (!datetime_check(dt)) raise_new("TypeError", "fromutc: argument must be a datetime");
    if (tzinfo_or_none(dt_of(dt)->tzinfo) != self) raise_new("ValueError", "fromutc: dt.tzinfo is not self");
    Ref off = datetime_utcoffset_of(dt);
    if (off.get() == None()) raise_new("ValueError", "fromutc: non-None utcoffset() result required");
    Ref dst = datetime_dst_of(dt);
    if (dst.get() == None()) raise_new("ValueError", "fromutc: non-None dst() result required");
    Ref d = delta_subtract(off.get(), dst.get());
    Ref result = add_datetime_timedelta(dt, d.get(), 1);
    dst = Ref{};
    dst = call_dst(tzinfo_or_none(dt_of(dt)->tzinfo), result.get());
    if (dst.get() == None()) raise_new("ValueError", "fromutc: tz.dst() gave inconsistent results; cannot convert");
    if (delta_bool_of(dst.get())) result = add_datetime_timedelta(result.get(), dst.get(), 1);
    return result;
}
// _PyObject_GetState: obj.__getstate__(), which for object's own is object_getstate_default(obj, 0), as the C passes
Ref object_getstate(Obj self) { return call_method(self, BELLA_NAME("__getstate__")); }
Ref tzinfo_reduce(Obj self, Args a) {
    noargs(a, "tzinfo.__reduce__");
    Ref getinitargs = optional_getattr(self, BELLA_NAME("__getinitargs__"));
    Ref args = getinitargs.get().is_unset() ? tuple_new({}) : invoke(getinitargs.get(), {});
    getinitargs = Ref{};
    Ref state = object_getstate(self);
    return tuple_new({Obj::of(type_of(self)), args.get(), state.get()});
}
Ref tzinfo_new(Obj, Args a) {                    // PyType_GenericNew: the object, whatever the arguments
    ClassObject* type = new_wrapper_class(a, T().tzinfo_);
    return own(allocate(type));
}

// ==== timezone (PyDateTime_TimeZone) ====

Ref timezone_new(Obj, Args a) {                  // the clinic's timezone_new; the type is not consulted (no subclass can exist)
    new_wrapper_class(a, T().timezone_);
    Ref keep;
    auto v = clinic_args("timezone", {"offset", "name"}, 0, 1, 2, past_first(a), keep);
    if (!is_subclass(type_of(v[0]), T().timedelta_))
        raise_new("TypeError", "timezone() argument 'offset' must be datetime.timedelta, not " + bad_type_name(v[0]));
    if (!v[1].is_unset()) unicode_arg(v[1], "timezone", "argument 'name'");
    return new_timezone(v[0], v[1]);
}
Ref timezone_richcompare(Obj self, Obj other, CmpOp op) {
    if (op != CmpOp::Eq && op != CmpOp::Ne) return not_implemented();
    if (!timezone_check(other)) return not_implemented();
    return delta_richcompare(tz_of(self)->offset, tz_of(other)->offset, op);
}
std::int64_t timezone_hash(Obj self) { return delta_hash(tz_of(self)->offset); }
void timezone_check_argument(Obj dt, const char* meth) {   // _timezone_check_argument
    if (dt == None() || datetime_check(dt)) return;
    raise_new("TypeError", std::string(meth) + "(dt) argument must be a datetime instance or None, not " + tp_name_200(dt));
}
Ref timezone_repr_of(Obj self) {
    const TimeZoneObject* z = tz_of(self);
    std::string type_name = tp_name(self);
    if (self == utc_timezone()) return str_new(type_name + ".utc");
    std::string offset = repr_text(z->offset);   // the C's %R arguments, the offset's first (RL-1190)
    if (z->name.is_unset()) return str_new(type_name + "(" + offset + ")");
    std::string name = repr_text(z->name);
    return str_new(type_name + "(" + offset + ", " + name + ")");
}
Ref timezone_str_of(Obj self) {
    const TimeZoneObject* z = tz_of(self);
    if (!z->name.is_unset()) return Ref::share(z->name);
    const DeltaObject* off = delta(z->offset);
    if (self == utc_timezone() || (off->days == 0 && off->seconds == 0 && off->microseconds == 0)) return str_new("UTC");
    char sign;
    Ref offset;
    if (off->days < 0) {
        sign = '-';
        offset = delta_negative_of(z->offset);
    } else {
        sign = '+';
        offset = Ref::share(z->offset);
    }
    int microseconds = delta(offset.get())->microseconds;
    int seconds = delta(offset.get())->seconds;
    offset = Ref{};
    int minutes = divmod_int(seconds, 60, &seconds);
    int hours = divmod_int(minutes, 60, &minutes);
    if (microseconds != 0) return str_new(fmt("UTC%c%02d:%02d:%02d.%06d", sign, hours, minutes, seconds, microseconds));
    if (seconds != 0) return str_new(fmt("UTC%c%02d:%02d:%02d", sign, hours, minutes, seconds));
    return str_new(fmt("UTC%c%02d:%02d", sign, hours, minutes));
}
Ref timezone_tzname(Obj self, Args a) {
    onearg(a, "timezone.tzname");
    timezone_check_argument(a.pos(0), "tzname");
    return timezone_str_of(self);
}
Ref timezone_utcoffset(Obj self, Args a) {
    onearg(a, "timezone.utcoffset");
    timezone_check_argument(a.pos(0), "utcoffset");
    return Ref::share(tz_of(self)->offset);
}
Ref timezone_dst(Obj, Args a) {
    onearg(a, "timezone.dst");
    timezone_check_argument(a.pos(0), "dst");
    return none_ref();
}
Ref timezone_fromutc(Obj self, Args a) {
    onearg(a, "timezone.fromutc");
    Obj arg = a.pos(0);
    if (!datetime_check(arg)) raise_new("TypeError", "fromutc: argument must be a datetime");
    if (dt_of(arg)->tzinfo.is_unset() || dt_of(arg)->tzinfo != self) raise_new("ValueError", "fromutc: dt.tzinfo is not self");
    return add_datetime_timedelta(arg, tz_of(self)->offset, 1);
}
Ref timezone_getinitargs(Obj self, Args a) {
    noargs(a, "timezone.__getinitargs__");
    const TimeZoneObject* z = tz_of(self);
    if (z->name.is_unset()) return tuple_new({z->offset});
    return tuple_new({z->offset, z->name});
}

// ==== time (PyDateTime_Time) ====

Ref time_hour(Obj self) { return int_from_i64(time_of(self)->hour); }
Ref time_minute(Obj self) { return int_from_i64(time_of(self)->minute); }
Ref time_second(Obj self) { return int_from_i64(time_of(self)->second); }
Ref time_microsecond(Obj self) { return int_from_i64(time_of(self)->microsecond); }
Ref time_tzinfo(Obj self) { return Ref::share(tzinfo_or_none(time_of(self)->tzinfo)); }
Ref time_fold(Obj self) { return int_from_i64(time_of(self)->fold); }
Ref time_from_pickle(ClassObject* type, const std::string& data, Obj tzinfo) {
    bool aware = tzinfo != None();
    if (aware && !tzinfo_check(tzinfo)) raise_new("TypeError", "bad tzinfo state arg");
    Ref self = own(allocate(type));
    TimeObject* me = time_of(self.get());
    const auto* p = reinterpret_cast<const unsigned char*>(data.data());
    me->hour = p[0];
    me->minute = p[1];
    me->second = p[2];
    me->microsecond = (p[3] << 16) | (p[4] << 8) | p[5];
    me->hashcode = -1;
    if (aware) set_tzinfo(me->tzinfo, tzinfo);
    if (p[0] & (1 << 7)) {
        me->hour -= 128;
        me->fold = 1;
    } else {
        me->fold = 0;
    }
    return self;
}
Ref time_new(Obj, Args a) {
    ClassObject* type = new_wrapper_class(a, T().time_);
    Args rest = past_first(a);
    if (rest.npos >= 1 && rest.npos <= 2) {
        Obj state = rest.pos(0);
        Obj tzinfo = rest.npos == 2 ? rest.pos(1) : None();
        if (is_kind(state, Kind::Bytes)) {
            const std::string& b = bytes_data(state);
            if (b.size() == 6 && (0x7F & static_cast<unsigned char>(b[0])) < 24) return time_from_pickle(type, b, tzinfo);
        } else if (str_check(state)) {
            const Str* s = static_cast<const Str*>(state.object());
            if (s->length == 6 && (0x7F & s->at(0)) < 24) return time_from_pickle(type, latin1_state(state, "time"), tzinfo);
        }
    }
    Ref keep;
    auto v = clinic_args("time", {"hour", "minute", "second", "microsecond", "tzinfo", "fold"}, 0, 0, 5, rest, keep);
    int hour = field_or(v[0], 0), minute = field_or(v[1], 0), second = field_or(v[2], 0), microsecond = field_or(v[3], 0);
    Obj tzinfo = v[4].is_unset() ? None() : v[4];
    int fold = field_or(v[5], 0);
    return new_time_ex2(hour, minute, second, microsecond, tzinfo, fold, type);
}
Ref time_strptime(Obj cls, Args a) { return strptime_for(cls, a, "_strptime_datetime_time"); }
Obj time_tzinfo_or_none(Obj self) { return tzinfo_or_none(time_of(self)->tzinfo); }   // GET_TIME_TZINFO
Ref time_utcoffset_of(Obj self) { return call_utcoffset(time_tzinfo_or_none(self), None()); }
Ref time_utcoffset(Obj self, Args a) {
    noargs(a, "time.utcoffset");
    return time_utcoffset_of(self);
}
Ref time_dst(Obj self, Args a) {
    noargs(a, "time.dst");
    return call_dst(time_tzinfo_or_none(self), None());
}
Ref time_tzname(Obj self, Args a) {
    noargs(a, "time.tzname");
    return call_tzname(time_tzinfo_or_none(self), None());
}
Ref time_repr_of(Obj self) {
    const TimeObject* t = time_of(self);
    std::string type_name = tp_name(self);
    Ref result;
    if (t->microsecond)
        result = str_new(type_name + fmt("(%d, %d, %d, %d)", t->hour, t->minute, t->second, t->microsecond));
    else if (t->second)
        result = str_new(type_name + fmt("(%d, %d, %d)", t->hour, t->minute, t->second));
    else
        result = str_new(type_name + fmt("(%d, %d)", t->hour, t->minute));
    if (!t->tzinfo.is_unset()) result = append_keyword_tzinfo(std::move(result), t->tzinfo);
    if (t->fold) result = append_keyword_fold(std::move(result), t->fold);
    return result;
}
Ref time_str_of(Obj self) { return call_method(self, BELLA_NAME("isoformat")); }
// the clinic's "str" converter: the str's UTF-8 as a C string, refused with a NUL inside
std::string c_string_arg(Obj v, const char* fname, const char* which) {
    unicode_arg(v, fname, which);
    auto text = utf8_of(v);
    if (!text) {                                 // PyUnicode_AsUTF8AndSize's UnicodeEncodeError: str.encode's own, strict
        Ref encode = getattr(Obj::of(T().str), BELLA_NAME("encode"));
        invoke(encode.get(), {v});
        throw std::logic_error("datetime: a str with a surrogate encoded");
    }
    if (text->find('\0') != std::string::npos) raise_new("ValueError", "embedded null character");
    return *text;
}
// the timespec's place in the C's table, or none for an unknown one; `us` is cut to milliseconds for that one
std::optional<std::size_t> timespec_index(const std::optional<std::string>& timespec, int& us) {
    static const char* const names[] = {"hours", "minutes", "seconds", "milliseconds", "microseconds"};
    if (!timespec || *timespec == "auto") return us == 0 ? 2 : 4;
    for (std::size_t i = 0; i < 5; ++i)
        if (*timespec == names[i]) {
            if (i == 3) us = us / 1000;
            return i;
        }
    return std::nullopt;
}
Ref time_isoformat(Obj self, Args a) {
    Ref keep;
    auto v = clinic_args("isoformat", {"timespec"}, 0, 0, 1, a, keep);
    std::optional<std::string> timespec;
    if (!v[0].is_unset()) timespec = c_string_arg(v[0], "isoformat", "argument 'timespec'");
    const TimeObject* t = time_of(self);
    int us = t->microsecond;
    auto given = timespec_index(timespec, us);
    if (!given) raise_new("ValueError", "Unknown timespec value");
    static const char* const specs[] = {"%02d", "%02d:%02d", "%02d:%02d:%02d", "%02d:%02d:%02d.%03d", "%02d:%02d:%02d.%06d"};
    std::string result = fmt(specs[*given], t->hour, t->minute, t->second, us);
    if (t->tzinfo.is_unset() || t->tzinfo == None()) return str_new(result);
    return str_new(result + format_utcoffset(":", t->tzinfo, None()));
}
Ref time_strftime(Obj self, Args a) {
    Ref keep;
    auto v = clinic_args("strftime", {"format"}, 0, 1, 1, a, keep);
    unicode_arg(v[0], "strftime", "argument 'format'");
    const TimeObject* t = time_of(self);
    Ref items[9] = {int_from_i64(1900), int_from_i64(1), int_from_i64(1), int_from_i64(t->hour), int_from_i64(t->minute),
                    int_from_i64(t->second), int_from_i64(0), int_from_i64(1), int_from_i64(-1)};
    Ref tuple = tuple_new({items[0].get(), items[1].get(), items[2].get(), items[3].get(), items[4].get(), items[5].get(), items[6].get(),
                           items[7].get(), items[8].get()});
    return wrap_strftime(self, v[0], tuple.get(), None());
}
Ref time_format(Obj self, Args a) { return format_dunder(self, a, "time.__format__"); }
Ref time_richcompare(Obj self, Obj other, CmpOp op) {
    if (!time_check(other)) return not_implemented();
    const TimeObject *a = time_of(self), *b = time_of(other);
    if (time_tzinfo_or_none(self) == time_tzinfo_or_none(other)) return diff_to_bool(memcmp_data(time_data(a), time_data(b)), op);
    Ref offset1 = time_utcoffset_of(self);
    Ref offset2 = time_utcoffset_of(other);
    if (offset1.get() == offset2.get() ||
        (delta_check(offset1.get()) && delta_check(offset2.get()) && delta_cmp(offset1.get(), offset2.get()) == 0))
        return diff_to_bool(memcmp_data(time_data(a), time_data(b)), op);
    if (offset1.get() != None() && offset2.get() != None()) {
        const DeltaObject *o1 = delta(offset1.get()), *o2 = delta(offset2.get());
        int offsecs1 = a->hour * 3600 + a->minute * 60 + a->second - o1->days * 86400 - o1->seconds;
        int offsecs2 = b->hour * 3600 + b->minute * 60 + b->second - o2->days * 86400 - o2->seconds;
        int diff = offsecs1 - offsecs2;
        if (diff == 0) diff = a->microsecond - b->microsecond;
        return diff_to_bool(diff, op);
    }
    if (op == CmpOp::Eq) return Ref::steal(boolean(false));
    if (op == CmpOp::Ne) return Ref::steal(boolean(true));
    raise_new("TypeError", "can't compare offset-naive and offset-aware times");
}
std::int64_t time_hash(Obj self) {
    TimeObject* t = time_of(self);
    if (t->hashcode != -1) return t->hashcode;
    Ref self0 = t->fold ? new_time_ex2(t->hour, t->minute, t->second, t->microsecond, time_tzinfo_or_none(self), 0, type_of(self))
                        : Ref::share(self);
    Ref offset = time_utcoffset_of(self0.get());
    self0 = Ref{};
    if (offset.get() == None()) {
        auto data = time_data(t);
        t->hashcode = buffer_hash(data.data(), data.size());
    } else {
        int seconds = t->hour * 3600 + t->minute * 60 + t->second;
        Ref temp1 = new_delta(0, seconds, t->microsecond, true);
        Ref temp2 = delta_subtract(temp1.get(), offset.get());
        temp1 = Ref{};
        t->hashcode = hash_of(temp2.get());
    }
    return t->hashcode;
}
Ref time_replace(Obj self, Args a) {
    Ref keep;
    auto v = clinic_args("replace", {"hour", "minute", "second", "microsecond", "tzinfo", "fold"}, 0, 0, 5, a, keep);
    const TimeObject* t = time_of(self);
    int hour = field_or(v[0], t->hour), minute = field_or(v[1], t->minute), second = field_or(v[2], t->second),
        microsecond = field_or(v[3], t->microsecond);
    Obj tzinfo = v[4].is_unset() ? time_tzinfo_or_none(self) : v[4];
    int fold = field_or(v[5], t->fold);
    return new_time_subclass_fold_ex(hour, minute, second, microsecond, tzinfo, fold, type_of(self));
}
Ref time_fromisoformat(Obj cls, Args a) {
    class_onearg(cls, a, "fromisoformat");
    Obj string = a.pos(0);
    unicode_arg(string, "fromisoformat", "argument");
    auto text = utf8_of(string);
    if (!text) invalid_isoformat(string);
    const char* p = text->c_str();
    std::size_t len = text->size();
    if (*p == 'T') {
        ++p;
        len -= 1;
    }
    int hour = 0, minute = 0, second = 0, microsecond = 0, tzoffset = 0, tzimicrosecond = 0;
    std::optional<std::string> pending;
    int rv = parse_isoformat_time(p, len, &hour, &minute, &second, &microsecond, &tzoffset, &tzimicrosecond, &pending);
    if (rv < 0) {
        if (rv == -6) raise_new("ValueError", *pending);
        invalid_isoformat(string);
    }
    if (hour == 24) {
        if (minute == 0 && second == 0 && microsecond == 0) hour = 0;
        else raise_new("ValueError", "minute, second, and microsecond must be 0 when hour is 24");
    }
    Ref tzinfo = tzinfo_from_isoformat_results(rv, tzoffset, tzimicrosecond);
    ClassObject* type = as_type(cls);
    if (type == T().time_) return new_time(hour, minute, second, microsecond, tzinfo.get(), 0);
    Ref h = int_from_i64(hour), m = int_from_i64(minute), s = int_from_i64(second), us = int_from_i64(microsecond);
    return invoke(cls, {h.get(), m.get(), s.get(), us.get(), tzinfo.get()});
}
Ref time_getstate(Obj self, int proto) {
    const TimeObject* t = time_of(self);
    std::string base = data_bytes(time_data(t));
    if (proto > 3 && t->fold) base[0] = static_cast<char>(static_cast<unsigned char>(base[0]) | (1 << 7));
    Ref basestate = bytes_new(base);
    if (t->tzinfo.is_unset() || t->tzinfo == None()) return tuple_new({basestate.get()});
    return tuple_new({basestate.get(), t->tzinfo});
}
Ref time_reduce_ex(Obj self, Args a) {
    onearg(a, "time.__reduce_ex__");
    int proto = as_c_int(a.pos(0));
    Ref state = time_getstate(self, proto);
    return tuple_new({Obj::of(type_of(self)), state.get()});
}
Ref time_reduce(Obj self, Args a) {
    noargs(a, "time.__reduce__");
    Ref state = time_getstate(self, 2);
    return tuple_new({Obj::of(type_of(self)), state.get()});
}

// ==== datetime (PyDateTime_DateTime) ====

Ref datetime_hour(Obj self) { return int_from_i64(dt_of(self)->hour); }
Ref datetime_minute(Obj self) { return int_from_i64(dt_of(self)->minute); }
Ref datetime_second(Obj self) { return int_from_i64(dt_of(self)->second); }
Ref datetime_microsecond(Obj self) { return int_from_i64(dt_of(self)->microsecond); }
Ref datetime_tzinfo(Obj self) { return Ref::share(tzinfo_or_none(dt_of(self)->tzinfo)); }
Ref datetime_fold(Obj self) { return int_from_i64(dt_of(self)->fold); }
Obj dt_tzinfo_or_none(Obj self) { return tzinfo_or_none(dt_of(self)->tzinfo); }   // GET_DT_TZINFO
Ref datetime_from_pickle(ClassObject* type, const std::string& data, Obj tzinfo) {
    bool aware = tzinfo != None();
    if (aware && !tzinfo_check(tzinfo)) raise_new("TypeError", "bad tzinfo state arg");
    Ref self = own(allocate(type));
    DateTimeObject* me = dt_of(self.get());
    const auto* p = reinterpret_cast<const unsigned char*>(data.data());
    me->year = (p[0] << 8) | p[1];
    me->month = p[2];
    me->day = p[3];
    me->hour = p[4];
    me->minute = p[5];
    me->second = p[6];
    me->microsecond = (p[7] << 16) | (p[8] << 8) | p[9];
    me->hashcode = -1;
    if (aware) set_tzinfo(me->tzinfo, tzinfo);
    if (p[2] & (1 << 7)) {
        me->month -= 128;
        me->fold = 1;
    } else {
        me->fold = 0;
    }
    return self;
}
Ref datetime_new(Obj, Args a) {
    ClassObject* type = new_wrapper_class(a, T().datetime_);
    Args rest = past_first(a);
    if (rest.npos >= 1 && rest.npos <= 2) {
        Obj state = rest.pos(0);
        Obj tzinfo = rest.npos == 2 ? rest.pos(1) : None();
        if (is_kind(state, Kind::Bytes)) {
            const std::string& b = bytes_data(state);
            if (b.size() == 10 && month_is_sane(static_cast<unsigned char>(b[2]) & 0x7F)) return datetime_from_pickle(type, b, tzinfo);
        } else if (str_check(state)) {
            const Str* s = static_cast<const Str*>(state.object());
            if (s->length == 10 && month_is_sane(s->at(2) & 0x7F)) return datetime_from_pickle(type, latin1_state(state, "datetime"), tzinfo);
        }
    }
    Ref keep;
    auto v = clinic_args("datetime", {"year", "month", "day", "hour", "minute", "second", "microsecond", "tzinfo", "fold"}, 0, 3, 8, rest,
                         keep);
    int year = as_c_int(v[0]), month = as_c_int(v[1]), day = as_c_int(v[2]);
    int hour = field_or(v[3], 0), minute = field_or(v[4], 0), second = field_or(v[5], 0), microsecond = field_or(v[6], 0);
    Obj tzinfo = v[7].is_unset() ? None() : v[7];
    int fold = field_or(v[8], 0);
    return new_datetime_ex2(year, month, day, hour, minute, second, microsecond, tzinfo, fold, type);
}

using TmFunc = void (*)(time_t, struct tm*);
constexpr long long max_fold_seconds = 24 * 3600;
constexpr long long epoch = 719163LL * 24 * 60 * 60;
long long utc_to_seconds(int year, int month, int day, int hour, int minute, int second) {
    if (year < MINYEAR || year > MAXYEAR) raise_new("ValueError", fmt("year must be in %d..%d, not %d", MINYEAR, MAXYEAR, year));
    long long ordinal = ymd_to_ord(year, month, day);
    return ((ordinal * 24 + hour) * 60 + minute) * 60 + second;
}
long long local(long long u) {
    struct tm local_time {};
    u -= epoch;
    time_t t = u;
    pytime_localtime(t, &local_time);
    return utc_to_seconds(local_time.tm_year + 1900, local_time.tm_mon + 1, local_time.tm_mday, local_time.tm_hour, local_time.tm_min,
                          local_time.tm_sec);
}
Ref datetime_from_timet_and_us(ClassObject* cls, TmFunc f, time_t timet, int us, Obj tzinfo) {
    struct tm tm {};
    f(timet, &tm);
    int year = tm.tm_year + 1900, month = tm.tm_mon + 1, day = tm.tm_mday, hour = tm.tm_hour, minute = tm.tm_min, fold = 0;
    int second = std::min(59, tm.tm_sec);        // a leap second the library inserts
    if (tzinfo == None() && f == pytime_localtime) {
        long long result_seconds = utc_to_seconds(year, month, day, hour, minute, second);
        long long probe_seconds = local(epoch + timet - max_fold_seconds);
        long long transition = result_seconds - probe_seconds - max_fold_seconds;
        if (transition < 0) {
            probe_seconds = local(epoch + timet + transition);
            if (probe_seconds == result_seconds) fold = 1;
        }
    }
    return new_datetime_subclass_fold_ex(year, month, day, hour, minute, second, us, tzinfo, fold, cls);
}
Ref datetime_from_timestamp(ClassObject* cls, TmFunc f, Obj timestamp, Obj tzinfo) {
    time_t timet;
    long us;
    object_to_timeval(timestamp, &timet, &us, Round::HalfEven);
    return datetime_from_timet_and_us(cls, f, timet, static_cast<int>(us), tzinfo);
}
Ref datetime_best_possible(ClassObject* cls, TmFunc f, Obj tzinfo) {
    struct timespec now {};
    if (clock_gettime(CLOCK_REALTIME, &now) != 0) raise_from_errno();   // PyTime_Time
    std::int64_t ns = static_cast<std::int64_t>(now.tv_sec) * 1000000000LL + now.tv_nsec;
    // _PyTime_AsTimevalTime_t, ROUND_HALF_EVEN: microseconds, then seconds and the rest
    std::int64_t x = ns / 1000, r = ns % 1000;
    std::int64_t abs_r = r < 0 ? -r : r;
    if (abs_r > 500 || (abs_r == 500 && ((x < 0 ? -x : x) & 1))) x += ns >= 0 ? 1 : -1;
    std::int64_t secs = x / 1000000, usec = x % 1000000;
    if (usec < 0) {
        usec += 1000000;
        secs -= 1;
    }
    return datetime_from_timet_and_us(cls, f, static_cast<time_t>(secs), static_cast<int>(usec), tzinfo);
}
Ref datetime_now(Obj cls, Args a) {
    Ref keep;
    auto v = clinic_args("now", {"tz"}, 0, 0, 1, a, keep);
    Obj tz = v[0].is_unset() ? None() : v[0];
    check_tzinfo_subclass(tz);
    Ref self = datetime_best_possible(as_type(cls), tz == None() ? pytime_localtime : pytime_gmtime, tz);
    if (tz != None()) return call_method(tz, BELLA_NAME("fromutc"), {self.get()});
    return self;
}
void warn_deprecated(const char* message) {      // PyErr_WarnEx(PyExc_DeprecationWarning, message, 1)
    Ref text = str_new(message);
    invoke(warning_function(false), {text.get(), Obj::of(exception_class("DeprecationWarning")), Obj::small(1)});
}
Ref datetime_utcnow(Obj cls, Args a) {
    class_noargs(cls, a, "utcnow");
    warn_deprecated("datetime.datetime.utcnow() is deprecated and scheduled for removal in a future version. Use timezone-aware "
                    "objects to represent datetimes in UTC: datetime.datetime.now(datetime.UTC).");
    return datetime_best_possible(as_type(cls), pytime_gmtime, None());
}
Ref datetime_fromtimestamp(Obj cls, Args a) {
    Ref keep;
    auto v = clinic_args("fromtimestamp", {"timestamp", "tz"}, 0, 1, 2, a, keep);
    Obj tzinfo = v[1].is_unset() ? None() : v[1];
    check_tzinfo_subclass(tzinfo);
    Ref self = datetime_from_timestamp(as_type(cls), tzinfo == None() ? pytime_localtime : pytime_gmtime, v[0], tzinfo);
    if (tzinfo != None()) return call_method(tzinfo, BELLA_NAME("fromutc"), {self.get()});
    return self;
}
Ref datetime_utcfromtimestamp(Obj cls, Args a) {
    class_onearg(cls, a, "utcfromtimestamp");
    warn_deprecated("datetime.datetime.utcfromtimestamp() is deprecated and scheduled for removal in a future version. Use "
                    "timezone-aware objects to represent datetimes in UTC: datetime.datetime.fromtimestamp(timestamp, datetime.UTC).");
    return datetime_from_timestamp(as_type(cls), pytime_gmtime, a.pos(0), None());
}
Ref datetime_strptime(Obj cls, Args a) { return strptime_for(cls, a, "_strptime_datetime_datetime"); }
Ref datetime_combine(Obj cls, Args a) {
    Ref keep;
    auto v = clinic_args("combine", {"date", "time", "tzinfo"}, 0, 2, 3, a, keep);
    if (!is_subclass(type_of(v[0]), T().date_)) raise_new("TypeError", "combine() argument 'date' must be datetime.date, not " + bad_type_name(v[0]));
    if (!is_subclass(type_of(v[1]), T().time_)) raise_new("TypeError", "combine() argument 'time' must be datetime.time, not " + bad_type_name(v[1]));
    const DateObject* d = date_of(v[0]);
    const TimeObject* t = time_of(v[1]);
    Obj tzinfo = v[2];
    if (tzinfo.is_unset()) tzinfo = tzinfo_or_none(t->tzinfo);
    return new_datetime_subclass_fold_ex(d->year, d->month, d->day, t->hour, t->minute, t->second, t->microsecond, tzinfo, t->fold,
                                         as_type(cls));
}
// _sanitize_isoformat_str: the code points with a surrogate separator (at 7, 8 or 10) made 'T'; none for a string under 7
std::optional<std::u32string> sanitize_isoformat_str(Obj dtstr) {
    std::u32string cps = code_points_of(dtstr);
    if (cps.size() < 7) return std::nullopt;
    for (std::size_t pos : {7, 8, 10}) {
        if (pos > cps.size()) break;
        // PyUnicode_READ at the length itself reads the string's terminating NUL, which is no surrogate
        char32_t c = pos < cps.size() ? cps[pos] : 0;
        if (c >= 0xd800 && c <= 0xdfff) {
            cps[pos] = U'T';
            break;
        }
    }
    return cps;
}
std::int64_t find_isoformat_datetime_separator(const char* dtstr, std::int64_t len) {
    const char date_separator = '-', week_indicator = 'W';
    if (len == 7) return 7;
    if (dtstr[4] == date_separator) {
        if (dtstr[5] == week_indicator) {        // YYYY-W??
            if (len < 8) return -1;
            if (len > 8 && dtstr[8] == date_separator) {   // YYYY-Www-D (10) or YYYY-Www-HH (8)
                if (len == 9) return -1;
                if (len > 10 && is_digit(dtstr[10])) return 8;
                return 10;
            }
            return 8;                            // YYYY-Www (8)
        }
        return 10;                               // YYYY-MM-DD (10)
    }
    if (dtstr[4] == week_indicator) {            // YYYYWww (7) or YYYYWwwd (8)
        std::size_t idx = 7;
        for (; idx < static_cast<std::size_t>(len); ++idx)
            if (!is_digit(dtstr[idx])) break;
        if (idx < 9) return static_cast<std::int64_t>(idx);
        return idx % 2 == 0 ? 7 : 8;
    }
    return 8;                                    // YYYYMMDD (8)
}
Ref datetime_fromisoformat(Obj cls, Args a) {
    class_onearg(cls, a, "fromisoformat");
    Obj string = a.pos(0);
    unicode_arg(string, "fromisoformat", "argument");
    auto clean = sanitize_isoformat_str(string);
    if (!clean) invalid_isoformat(string);
    for (char32_t c : *clean)                    // PyUnicode_AsUTF8AndSize: a surrogate left is an invalid string here
        if (c >= 0xd800 && c <= 0xdfff) invalid_isoformat(string);
    Ref clean_str = str_from_codepoints(*clean);
    const std::string text = name_arg(clean_str.get())->text;
    const char* dt_ptr = text.c_str();
    auto len = static_cast<std::int64_t>(text.size());
    const std::int64_t separator_location = find_isoformat_datetime_separator(dt_ptr, len);
    const char* p = dt_ptr;
    int year = 0, month = 0, day = 0, hour = 0, minute = 0, second = 0, microsecond = 0, tzoffset = 0, tzusec = 0;
    // the date runs up to the separator (a size_t in the C: -1 is the largest)
    int rv = parse_isoformat_date(p, static_cast<std::size_t>(separator_location), &year, &month, &day);
    std::optional<std::string> pending;
    if (!rv && len > separator_location) {
        p += separator_location;
        if ((p[0] & 0x80) == 0) {
            p += 1;
        } else {
            switch (p[0] & 0xf0) {
                case 0xe0: p += 3; break;
                case 0xf0: p += 4; break;
                default: p += 2; break;
            }
        }
        len -= (p - dt_ptr);
        rv = parse_isoformat_time(p, static_cast<std::size_t>(len), &hour, &minute, &second, &microsecond, &tzoffset, &tzusec, &pending);
        if (rv == -6) raise_new("ValueError", *pending);
    }
    if (rv < 0) invalid_isoformat(string);
    Ref tzinfo = tzinfo_from_isoformat_results(rv, tzoffset, tzusec);
    if (hour == 24 && month >= 1 && month <= 12) {
        int d_in_month = days_in_month(year, month);
        if (day <= d_in_month) {
            if (minute == 0 && second == 0 && microsecond == 0) {   // midnight of the next day
                hour = 0;
                day += 1;
                if (day > d_in_month) {
                    day = 1;
                    month += 1;
                    if (month > 12) {
                        month = 1;
                        year += 1;
                    }
                }
            } else {
                raise_new("ValueError", "minute, second, and microsecond must be 0 when hour is 24");
            }
        }
    }
    return new_datetime_subclass_ex(year, month, day, hour, minute, second, microsecond, tzinfo.get(), as_type(cls));
}
Ref datetime_utcoffset_of(Obj self) { return call_utcoffset(dt_tzinfo_or_none(self), self); }
Ref datetime_dst_of(Obj self) { return call_dst(dt_tzinfo_or_none(self), self); }
Ref datetime_utcoffset(Obj self, Args a) {
    noargs(a, "datetime.utcoffset");
    return datetime_utcoffset_of(self);
}
Ref datetime_dst(Obj self, Args a) {
    noargs(a, "datetime.dst");
    return datetime_dst_of(self);
}
Ref datetime_tzname(Obj self, Args a) {
    noargs(a, "datetime.tzname");
    return call_tzname(dt_tzinfo_or_none(self), self);
}
Ref add_datetime_timedelta(Obj date, Obj d, int factor) {
    const DateTimeObject* dt = dt_of(date);
    const DeltaObject* dd = delta(d);
    int year = dt->year, month = dt->month, day = dt->day + dd->days * factor;
    int hour = dt->hour, minute = dt->minute, second = dt->second + dd->seconds * factor;
    int microsecond = dt->microsecond + dd->microseconds * factor;
    normalize_datetime(&year, &month, &day, &hour, &minute, &second, &microsecond);
    return new_datetime_subclass_ex(year, month, day, hour, minute, second, microsecond, dt_tzinfo_or_none(date), type_of(date));
}
Ref datetime_add(Obj left, Obj right) {
    if (datetime_check(left)) {
        if (delta_check(right)) return add_datetime_timedelta(left, right, 1);
    } else if (delta_check(left)) {
        return add_datetime_timedelta(right, left, 1);
    }
    return not_implemented();
}
Ref datetime_subtract(Obj left, Obj right) {
    if (!datetime_check(left)) return not_implemented();
    if (datetime_check(right)) {
        Ref offset1, offset2;
        if (dt_tzinfo_or_none(left) == dt_tzinfo_or_none(right)) {
            offset1 = none_ref();
            offset2 = none_ref();
        } else {
            offset1 = datetime_utcoffset_of(left);
            offset2 = datetime_utcoffset_of(right);
            if ((offset1.get() != None()) != (offset2.get() != None()))
                raise_new("TypeError", "can't subtract offset-naive and offset-aware datetimes");
        }
        Ref offdiff;
        if (offset1.get() != offset2.get() && delta_cmp(offset1.get(), offset2.get()) != 0) offdiff = delta_subtract(offset1.get(), offset2.get());
        offset1 = Ref{};
        offset2 = Ref{};
        const DateTimeObject *l = dt_of(left), *r = dt_of(right);
        int delta_d = ymd_to_ord(l->year, l->month, l->day) - ymd_to_ord(r->year, r->month, r->day);
        int delta_s = (l->hour - r->hour) * 3600 + (l->minute - r->minute) * 60 + (l->second - r->second);
        int delta_us = l->microsecond - r->microsecond;
        Ref result = new_delta(delta_d, delta_s, delta_us, true);
        if (!offdiff.get().is_unset()) result = delta_subtract(result.get(), offdiff.get());
        return result;
    }
    if (delta_check(right)) return add_datetime_timedelta(left, right, -1);
    return not_implemented();
}
Ref datetime_repr_of(Obj self) {
    const DateTimeObject* d = dt_of(self);
    std::string type_name = tp_name(self);
    Ref baserepr;
    if (d->microsecond)
        baserepr = str_new(type_name + fmt("(%d, %d, %d, %d, %d, %d, %d)", d->year, d->month, d->day, d->hour, d->minute, d->second, d->microsecond));
    else if (d->second)
        baserepr = str_new(type_name + fmt("(%d, %d, %d, %d, %d, %d)", d->year, d->month, d->day, d->hour, d->minute, d->second));
    else
        baserepr = str_new(type_name + fmt("(%d, %d, %d, %d, %d)", d->year, d->month, d->day, d->hour, d->minute));
    if (d->fold != 0) baserepr = append_keyword_fold(std::move(baserepr), d->fold);
    if (d->tzinfo.is_unset()) return baserepr;
    return append_keyword_tzinfo(std::move(baserepr), d->tzinfo);
}
Ref datetime_str_of(Obj self) {
    Ref space = str_new(" ");
    return call_method(self, BELLA_NAME("isoformat"), {space.get()});
}
std::u32string ascii_u32(const std::string& s) { return std::u32string(s.begin(), s.end()); }
Ref datetime_isoformat(Obj self, Args a) {
    Ref keep;
    auto v = clinic_args("isoformat", {"sep", "timespec"}, 0, 0, 2, a, keep);
    char32_t sep = U'T';
    if (!v[0].is_unset()) {
        if (!str_check(v[0])) raise_new("TypeError", "isoformat() argument 'sep' must be a unicode character, not " + bad_type_name(v[0]));
        const Str* s = static_cast<const Str*>(v[0].object());
        if (s->length != 1)
            raise_new("TypeError", "isoformat(): argument 'sep' must be a unicode character, not a string of length " + std::to_string(s->length));
        sep = s->at(0);
    }
    std::optional<std::string> timespec;
    if (!v[1].is_unset()) timespec = c_string_arg(v[1], "isoformat", "argument 'timespec'");
    const DateTimeObject* d = dt_of(self);
    int us = d->microsecond;
    auto given = timespec_index(timespec, us);
    if (!given) raise_new("ValueError", "Unknown timespec value");
    static const char* const specs[] = {"%02d", "%02d:%02d", "%02d:%02d:%02d", "%02d:%02d:%02d.%03d", "%02d:%02d:%02d.%06d"};
    std::u32string text = ascii_u32(fmt("%04d-%02d-%02d", d->year, d->month, d->day));
    text.push_back(sep);
    text += ascii_u32(fmt(specs[*given], d->hour, d->minute, d->second, us));
    if (!d->tzinfo.is_unset()) text += ascii_u32(format_utcoffset(":", d->tzinfo, self));
    return str_from_codepoints(text);
}
Ref datetime_ctime(Obj self, Args a) {
    noargs(a, "datetime.ctime");
    const DateTimeObject* d = dt_of(self);
    return format_ctime(d, d->hour, d->minute, d->second);
}
Ref flip_fold(Obj dt) {
    const DateTimeObject* d = dt_of(dt);
    return new_datetime_ex2(d->year, d->month, d->day, d->hour, d->minute, d->second, d->microsecond, dt_tzinfo_or_none(dt), !d->fold,
                            type_of(dt));
}
Ref get_flip_fold_offset(Obj dt) {
    Ref flip_dt = flip_fold(dt);
    return datetime_utcoffset_of(flip_dt.get());
}
bool pep495_eq_exception(Obj self, Obj other, Obj offset_self, Obj offset_other) {
    Ref flip_offset = get_flip_fold_offset(self);
    if (flip_offset.get() != offset_self && delta_cmp(flip_offset.get(), offset_self)) return true;
    flip_offset = get_flip_fold_offset(other);
    return flip_offset.get() != offset_other && delta_cmp(flip_offset.get(), offset_other);
}
Ref datetime_richcompare(Obj self, Obj other, CmpOp op) {
    if (!datetime_check(other)) return not_implemented();
    if (dt_tzinfo_or_none(self) == dt_tzinfo_or_none(other))
        return diff_to_bool(memcmp_data(datetime_data(dt_of(self)), datetime_data(dt_of(other))), op);
    Ref offset1 = datetime_utcoffset_of(self);
    Ref offset2 = datetime_utcoffset_of(other);
    bool eq_or_ne = op == CmpOp::Eq || op == CmpOp::Ne;
    if (offset1.get() == offset2.get() ||
        (delta_check(offset1.get()) && delta_check(offset2.get()) && delta_cmp(offset1.get(), offset2.get()) == 0)) {
        int diff = memcmp_data(datetime_data(dt_of(self)), datetime_data(dt_of(other)));
        if (eq_or_ne && diff == 0 && pep495_eq_exception(self, other, offset1.get(), offset2.get())) diff = 1;
        return diff_to_bool(diff, op);
    }
    if (offset1.get() != None() && offset2.get() != None()) {
        Ref d = datetime_subtract(self, other);
        int diff = delta(d.get())->days;
        if (diff == 0) diff = delta(d.get())->seconds | delta(d.get())->microseconds;
        d = Ref{};
        if (eq_or_ne && diff == 0 && pep495_eq_exception(self, other, offset1.get(), offset2.get())) diff = 1;
        return diff_to_bool(diff, op);
    }
    if (op == CmpOp::Eq) return Ref::steal(boolean(false));
    if (op == CmpOp::Ne) return Ref::steal(boolean(true));
    raise_new("TypeError", "can't compare offset-naive and offset-aware datetimes");
}
std::int64_t datetime_hash(Obj self) {
    DateTimeObject* d = dt_of(self);
    if (d->hashcode != -1) return d->hashcode;
    Ref self0 = d->fold ? new_datetime_ex2(d->year, d->month, d->day, d->hour, d->minute, d->second, d->microsecond, dt_tzinfo_or_none(self), 0,
                                           type_of(self))
                        : Ref::share(self);
    Ref offset = datetime_utcoffset_of(self0.get());
    self0 = Ref{};
    if (offset.get() == None()) {
        auto data = datetime_data(d);
        d->hashcode = buffer_hash(data.data(), data.size());
    } else {
        int days = ymd_to_ord(d->year, d->month, d->day);
        int seconds = d->hour * 3600 + d->minute * 60 + d->second;
        Ref temp1 = new_delta(days, seconds, d->microsecond, true);
        Ref temp2 = delta_subtract(temp1.get(), offset.get());
        temp1 = Ref{};
        d->hashcode = hash_of(temp2.get());
    }
    return d->hashcode;
}
Ref datetime_replace(Obj self, Args a) {
    Ref keep;
    auto v = clinic_args("replace", {"year", "month", "day", "hour", "minute", "second", "microsecond", "tzinfo", "fold"}, 0, 0, 8, a, keep);
    const DateTimeObject* d = dt_of(self);
    int year = field_or(v[0], d->year), month = field_or(v[1], d->month), day = field_or(v[2], d->day), hour = field_or(v[3], d->hour),
        minute = field_or(v[4], d->minute), second = field_or(v[5], d->second), microsecond = field_or(v[6], d->microsecond);
    Obj tzinfo = v[7].is_unset() ? dt_tzinfo_or_none(self) : v[7];
    int fold = field_or(v[8], d->fold);
    return new_datetime_subclass_fold_ex(year, month, day, hour, minute, second, microsecond, tzinfo, fold, type_of(self));
}
Ref local_timezone_from_timestamp(time_t timestamp) {
    struct tm local_time_tm {};
    pytime_localtime(timestamp, &local_time_tm);
    const char* zone = local_time_tm.tm_zone;
    Ref d = new_delta(0, static_cast<int>(local_time_tm.tm_gmtoff), 0, true);
    Ref nameo;
    if (zone != nullptr) {                       // PyUnicode_DecodeLocale(zone, "surrogateescape"): UTF-8 mode's decoder
        Ref raw = bytes_new(zone);
        Ref encoding = str_new("utf-8"), errors = str_new("surrogateescape");
        nameo = str_from_bytes(raw.get(), encoding.get(), errors.get());
    }
    return new_timezone(d.get(), nameo.get());
}
Ref datetime_epoch() {                           // the state's epoch: datetime(1970, 1, 1, tzinfo=timezone.utc)
    static Obj made;
    if (made.is_unset()) made = new_datetime(1970, 1, 1, 0, 0, 0, 0, utc_timezone(), 0).release();
    return Ref::share(made);
}
Ref local_timezone(Obj utc_time) {
    Ref e = datetime_epoch();
    Ref d = datetime_subtract(utc_time, e.get());
    Ref one_second = new_delta(0, 1, 0, false);
    Ref seconds = divide_timedelta_timedelta(d.get(), one_second.get());
    time_t timestamp = long_as_time_t(seconds.get());
    return local_timezone_from_timestamp(timestamp);
}
long long local_to_seconds(int year, int month, int day, int hour, int minute, int second, int fold) {
    long long t = utc_to_seconds(year, month, day, hour, minute, second);
    long long lt = local(t);
    long long a = lt - t;
    long long u1 = t - a;
    long long t1 = local(u1);
    long long b;
    if (t1 == t) {
        long long u2 = fold ? u1 + max_fold_seconds : u1 - max_fold_seconds;
        lt = local(u2);
        b = lt - u2;
        if (a == b) return u1;
    } else {
        b = t1 - u1;
    }
    long long u2 = t - b;
    long long t2 = local(u2);
    if (t2 == t) return u2;
    if (t1 == t) return u1;
    return fold ? std::min(u1, u2) : std::max(u1, u2);
}
Ref local_timezone_from_local(Obj local_dt) {
    const DateTimeObject* d = dt_of(local_dt);
    int fold = d->fold;
    long long seconds = local_to_seconds(d->year, d->month, d->day, d->hour, d->minute, d->second, fold);
    long long seconds2 = local_to_seconds(d->year, d->month, d->day, d->hour, d->minute, d->second, !fold);
    if (seconds2 != seconds && (seconds2 > seconds) == static_cast<bool>(fold)) seconds = seconds2;
    time_t timestamp = seconds - epoch;
    return local_timezone_from_timestamp(timestamp);
}
DateTimeObject* datetime_result(Obj v) {         // a subclass's constructor gave back something the C reads as a datetime
    if (!datetime_check(v))
        throw NotImplemented("datetime.astimezone of a datetime subclass whose constructor returns no datetime (the C reads its fields as a "
                             "datetime's)");
    return dt_of(v);
}
Ref datetime_astimezone(Obj self, Args a) {
    Ref keep;
    auto v = clinic_args("astimezone", {"tz"}, 0, 0, 1, a, keep);
    Obj tzinfo = v[0].is_unset() ? None() : v[0];
    check_tzinfo_subclass(tzinfo);
    Ref self_tzinfo;
    Ref offset;
    bool naive = dt_of(self)->tzinfo.is_unset() || dt_of(self)->tzinfo == None();
    while (true) {
        if (naive) self_tzinfo = local_timezone_from_local(self);
        else self_tzinfo = Ref::share(dt_of(self)->tzinfo);
        if (self_tzinfo.get() == tzinfo) return Ref::share(self);
        offset = call_utcoffset(self_tzinfo.get(), self);
        self_tzinfo = Ref{};
        if (offset.get() == None()) {
            naive = true;
            continue;
        }
        break;
    }
    Ref result = add_datetime_timedelta(self, offset.get(), -1);
    offset = Ref{};
    DateTimeObject* r = datetime_result(result.get());
    if (r->tzinfo.is_unset()) {
        result = new_datetime_ex2(r->year, r->month, r->day, r->hour, r->minute, r->second, r->microsecond, utc_timezone(), r->fold,
                                  type_of(result.get()));
        r = dt_of(result.get());
    } else {
        Obj old = r->tzinfo;
        incref(utc_timezone());
        r->tzinfo = utc_timezone();
        decref(old);
    }
    Ref tz = tzinfo == None() ? local_timezone(result.get()) : Ref::share(tzinfo);
    Obj old = r->tzinfo;
    r->tzinfo = tz.release();
    decref(old);
    return call_method(r->tzinfo, BELLA_NAME("fromutc"), {result.get()});
}
Ref datetime_timetuple(Obj self, Args a) {
    noargs(a, "datetime.timetuple");
    const DateTimeObject* d = dt_of(self);
    int dstflag = -1;
    if (!d->tzinfo.is_unset() && d->tzinfo != None()) {
        Ref dst = call_dst(d->tzinfo, self);
        if (dst.get() != None()) dstflag = delta_bool_of(dst.get()) ? 1 : 0;
    }
    return build_struct_time(d->year, d->month, d->day, d->hour, d->minute, d->second, dstflag);
}
Ref datetime_timestamp(Obj self, Args a) {
    noargs(a, "datetime.timestamp");
    const DateTimeObject* d = dt_of(self);
    if (!d->tzinfo.is_unset() && d->tzinfo != None()) {
        Ref e = datetime_epoch();
        Ref dd = datetime_subtract(self, e.get());
        Ref total_microseconds = delta_to_microseconds(dd.get());
        return binary(BinOp::TrueDiv, total_microseconds.get(), us_per_second().get());
    }
    long long seconds = local_to_seconds(d->year, d->month, d->day, d->hour, d->minute, d->second, d->fold);
    return float_ref(static_cast<double>(seconds - epoch) + d->microsecond / 1e6);
}
Ref datetime_getdate(Obj self, Args a) {
    noargs(a, "datetime.date");
    const DateTimeObject* d = dt_of(self);
    return new_date(d->year, d->month, d->day);
}
Ref datetime_gettime(Obj self, Args a) {
    noargs(a, "datetime.time");
    const DateTimeObject* d = dt_of(self);
    return new_time(d->hour, d->minute, d->second, d->microsecond, None(), d->fold);
}
Ref datetime_gettimetz(Obj self, Args a) {
    noargs(a, "datetime.timetz");
    const DateTimeObject* d = dt_of(self);
    return new_time(d->hour, d->minute, d->second, d->microsecond, dt_tzinfo_or_none(self), d->fold);
}
Ref datetime_utctimetuple(Obj self, Args a) {
    noargs(a, "datetime.utctimetuple");
    Obj tzinfo = dt_tzinfo_or_none(self);
    Ref utcself = Ref::share(self);
    if (tzinfo != None()) {
        Ref offset = call_utcoffset(tzinfo, self);
        if (offset.get() != None()) utcself = add_datetime_timedelta(self, offset.get(), -1);
    }
    const DateTimeObject* u = datetime_result(utcself.get());
    int y = u->year, m = u->month, d = u->day, hh = u->hour, mm = u->minute, ss = u->second;
    utcself = Ref{};
    return build_struct_time(y, m, d, hh, mm, ss, 0);
}
Ref datetime_getstate(Obj self, int proto) {
    const DateTimeObject* d = dt_of(self);
    std::string base = data_bytes(datetime_data(d));
    if (proto > 3 && d->fold) base[2] = static_cast<char>(static_cast<unsigned char>(base[2]) | (1 << 7));
    Ref basestate = bytes_new(base);
    if (d->tzinfo.is_unset() || d->tzinfo == None()) return tuple_new({basestate.get()});
    return tuple_new({basestate.get(), d->tzinfo});
}
Ref datetime_reduce_ex(Obj self, Args a) {
    onearg(a, "datetime.__reduce_ex__");
    int proto = as_c_int(a.pos(0));
    Ref state = datetime_getstate(self, proto);
    return tuple_new({Obj::of(type_of(self)), state.get()});
}
Ref datetime_reduce(Obj self, Args a) {
    noargs(a, "datetime.__reduce__");
    Ref state = datetime_getstate(self, 2);
    return tuple_new({Obj::of(type_of(self)), state.get()});
}

// ==== the slots as CPython's wrappers show them (wrap_binaryfunc_l/_r, wrap_richcmpfunc, wrap_hashfunc, wrap_unaryfunc) ====

using BinFn = Ref (*)(Obj, Obj);
using UnFn = Ref (*)(Obj);
using CmpFn = Ref (*)(Obj, Obj, CmpOp);
using HashFn = std::int64_t (*)(Obj);
template <BinFn fn, const char* name>
Ref binary_l(Obj self, Args a) {
    wrapper_args(a, name, 1);
    return fn(self, a.pos(0));
}
template <BinFn fn, const char* name>
Ref binary_r(Obj self, Args a) {
    wrapper_args(a, name, 1);
    return fn(a.pos(0), self);
}
template <UnFn fn, const char* name>
Ref unary(Obj self, Args a) {
    wrapper_args(a, name, 0);
    return fn(self);
}
template <CmpFn fn, CmpOp op, const char* name>
Ref richcmp(Obj self, Args a) {
    wrapper_args(a, name, 1);
    return fn(self, a.pos(0), op);
}
template <HashFn fn>
Ref hash_wrapper(Obj self, Args a) {
    wrapper_args(a, "__hash__", 0);
    return int_from_i64(fn(self));
}
Ref delta_bool_wrapper(Obj self, Args a) {
    wrapper_args(a, "__bool__", 0);
    return Ref::steal(boolean(delta_bool_of(self)));
}
constexpr char n_add[] = "__add__", n_radd[] = "__radd__", n_sub[] = "__sub__", n_rsub[] = "__rsub__", n_mul[] = "__mul__",
               n_rmul[] = "__rmul__", n_mod[] = "__mod__", n_rmod[] = "__rmod__", n_divmod[] = "__divmod__", n_rdivmod[] = "__rdivmod__",
               n_floordiv[] = "__floordiv__", n_rfloordiv[] = "__rfloordiv__", n_truediv[] = "__truediv__", n_rtruediv[] = "__rtruediv__",
               n_neg[] = "__neg__", n_pos[] = "__pos__", n_abs[] = "__abs__", n_repr[] = "__repr__", n_str[] = "__str__", n_lt[] = "__lt__",
               n_le[] = "__le__", n_eq[] = "__eq__", n_ne[] = "__ne__", n_gt[] = "__gt__", n_ge[] = "__ge__";
template <CmpFn fn>
void put_richcompare(ClassObject* c) {
    put_method(c, "__lt__", richcmp<fn, CmpOp::Lt, n_lt>);
    put_method(c, "__le__", richcmp<fn, CmpOp::Le, n_le>);
    put_method(c, "__eq__", richcmp<fn, CmpOp::Eq, n_eq>);
    put_method(c, "__ne__", richcmp<fn, CmpOp::Ne, n_ne>);
    put_method(c, "__gt__", richcmp<fn, CmpOp::Gt, n_gt>);
    put_method(c, "__ge__", richcmp<fn, CmpOp::Ge, n_ge>);
}
template <BinFn fn, const char* name, const char* rname>
void put_binary(ClassObject* c) {
    put_method(c, name, binary_l<fn, name>);
    put_method(c, rname, binary_r<fn, rname>);
}

// the clinic's replace, under the name __replace__ too (METH_FASTCALL|METH_KEYWORDS with the same parser)
void put_replace(ClassObject* c, NativeFn fn) {
    put_method(c, "replace", fn);
    put_method(c, "__replace__", fn);
}

void order_like_cpython(ClassObject* c, std::initializer_list<const char*> names) {   // the dict's entries in CPython's order
    auto items = c->attrs.take_all();
    for (const char* n : names) {
        const Str* k = intern(n);
        auto it = std::find_if(items.begin(), items.end(), [&](const auto& e) { return e.first == k; });
        if (it == items.end()) throw std::logic_error(std::string("datetime: no ") + n + " in " + c->name);
        c->attrs.set(k, it->second);
        it->first = nullptr;
    }
    for (const auto& e : items)
        if (e.first != nullptr) throw std::logic_error("datetime: " + c->name + "." + e.first->text + " is not in CPython's dict");
    c->bump();                                   // PyType_Modified
}
ClassObject* make_type(const char* name, ClassObject* base) {   // a static type of datetime's: "datetime.<name>", no __module__ in its dict
    ClassObject* c = builtin_type(name, {base});
    c->name_prefix = 9;
    c->qualname = c->name.substr(9);
    return c;
}
void finish_type(ClassObject* c) {               // the names table's docstring and descriptor kinds, as for a type of builtins
    present_builtin_class(c);
}

Ref create_timezone_from_delta(int days, int sec, int ms, bool normalize) {
    Ref d = new_delta(days, sec, ms, normalize);
    return create_timezone(d.get(), Obj{});
}

void make_types() {
    Types& t = types();
    if (t.timedelta_ != nullptr) return;
    destroyer(Kind::Delta) = [](Object* o) { detail::free_object(static_cast<DeltaObject*>(o)); };
    destroyer(Kind::Date) = [](Object* o) { detail::free_object(static_cast<DateObject*>(o)); };
    destroyer(Kind::DateTime) = [](Object* o) {  // datetime_dealloc
        auto* d = static_cast<DateTimeObject*>(o);
        decref(std::exchange(d->tzinfo, Obj{}));
        detail::free_object(d);
    };
    destroyer(Kind::Time) = [](Object* o) {      // time_dealloc
        auto* d = static_cast<TimeObject*>(o);
        decref(std::exchange(d->tzinfo, Obj{}));
        detail::free_object(d);
    };
    destroyer(Kind::TZInfo) = [](Object* o) { detail::free_object(static_cast<TZInfoObject*>(o)); };
    destroyer(Kind::TimeZone) = [](Object* o) {  // timezone_dealloc
        auto* z = static_cast<TimeZoneObject*>(o);
        decref(std::exchange(z->offset, Obj{}));
        decref(std::exchange(z->name, Obj{}));
        detail::free_object(z);
    };
    // no tp_traverse in the C: a cycle through a datetime's tzinfo is not the collector's there either

    t.date_ = make_type("datetime.date", t.object);
    t.datetime_ = make_type("datetime.datetime", t.date_);
    t.time_ = make_type("datetime.time", t.object);
    t.timedelta_ = make_type("datetime.timedelta", t.object);
    t.tzinfo_ = make_type("datetime.tzinfo", t.object);
    t.timezone_ = make_type("datetime.timezone", t.tzinfo_);
    t.isocalendar_date_ = make_type("datetime.IsoCalendarDate", t.tuple);   // PyType_FromModuleAndSpec: its __module__ in its dict
    t.isocalendar_date_->attrs.set(BELLA_NAME("__module__"), Obj::of(intern("datetime")));

    ClassObject* c = t.timedelta_;
    put_new(c, delta_new);
    put_binary<delta_add, n_add, n_radd>(c);
    put_binary<delta_subtract, n_sub, n_rsub>(c);
    put_binary<delta_multiply, n_mul, n_rmul>(c);
    put_binary<delta_remainder, n_mod, n_rmod>(c);
    put_binary<delta_divmod, n_divmod, n_rdivmod>(c);
    put_binary<delta_divide, n_floordiv, n_rfloordiv>(c);
    put_binary<delta_truedivide, n_truediv, n_rtruediv>(c);
    put_method(c, "__neg__", unary<delta_negative_of, n_neg>);
    put_method(c, "__pos__", unary<delta_positive_of, n_pos>);
    put_method(c, "__abs__", unary<delta_abs_of, n_abs>);
    put_method(c, "__bool__", delta_bool_wrapper);
    put_method(c, "__repr__", unary<delta_repr_of, n_repr>);
    put_method(c, "__str__", unary<delta_str_of, n_str>);
    put_method(c, "__hash__", hash_wrapper<delta_hash>);
    put_richcompare<delta_richcompare>(c);
    put_method(c, "total_seconds", delta_total_seconds);
    put_method(c, "__reduce__", delta_reduce);
    put_getset(c, "days", delta_days);
    put_getset(c, "seconds", delta_seconds);
    put_getset(c, "microseconds", delta_microseconds);

    c = t.date_;
    put_new(c, date_new);
    put_method(c, "fromtimestamp", date_fromtimestamp_m, Binding::ClassMethod);
    put_method(c, "fromordinal", date_fromordinal, Binding::ClassMethod);
    put_method(c, "fromisoformat", date_fromisoformat, Binding::ClassMethod);
    put_method(c, "fromisocalendar", date_fromisocalendar, Binding::ClassMethod);
    put_method(c, "strptime", date_strptime, Binding::ClassMethod);
    put_method(c, "today", date_today, Binding::ClassMethod);
    put_method(c, "ctime", date_ctime);
    put_method(c, "strftime", date_strftime);
    put_method(c, "__format__", date_format);
    put_method(c, "timetuple", date_timetuple);
    put_method(c, "isocalendar", date_isocalendar);
    put_method(c, "isoformat", date_isoformat);
    put_method(c, "isoweekday", date_isoweekday);
    put_method(c, "toordinal", date_toordinal);
    put_method(c, "weekday", date_weekday);
    put_replace(c, date_replace);
    put_method(c, "__reduce__", date_reduce);
    put_binary<date_add, n_add, n_radd>(c);
    put_binary<date_subtract, n_sub, n_rsub>(c);
    put_method(c, "__repr__", unary<date_repr_of, n_repr>);
    put_method(c, "__str__", unary<date_str_of, n_str>);
    put_method(c, "__hash__", hash_wrapper<date_hash>);
    put_richcompare<date_richcompare>(c);
    put_getset(c, "year", date_year);
    put_getset(c, "month", date_month);
    put_getset(c, "day", date_day);

    c = t.isocalendar_date_;
    put_new(c, iso_calendar_date_new);
    put_method(c, "__repr__", iso_calendar_date_repr);
    put_method(c, "__reduce__", iso_calendar_date_reduce);
    put_getset(c, "year", iso_calendar_date_year);
    put_getset(c, "week", iso_calendar_date_week);
    put_getset(c, "weekday", iso_calendar_date_weekday);

    c = t.tzinfo_;
    put_new(c, tzinfo_new);
    put_method(c, "tzname", tzinfo_tzname);
    put_method(c, "utcoffset", tzinfo_utcoffset);
    put_method(c, "dst", tzinfo_dst);
    put_method(c, "fromutc", tzinfo_fromutc);
    put_method(c, "__reduce__", tzinfo_reduce);

    c = t.timezone_;
    put_new(c, timezone_new);
    put_method(c, "tzname", timezone_tzname);
    put_method(c, "utcoffset", timezone_utcoffset);
    put_method(c, "dst", timezone_dst);
    put_method(c, "fromutc", timezone_fromutc);
    put_method(c, "__getinitargs__", timezone_getinitargs);
    put_method(c, "__repr__", unary<timezone_repr_of, n_repr>);
    put_method(c, "__str__", unary<timezone_str_of, n_str>);
    put_method(c, "__hash__", hash_wrapper<timezone_hash>);
    put_richcompare<timezone_richcompare>(c);

    c = t.time_;
    put_new(c, time_new);
    put_method(c, "fromisoformat", time_fromisoformat, Binding::ClassMethod);
    put_method(c, "strptime", time_strptime, Binding::ClassMethod);
    put_method(c, "isoformat", time_isoformat);
    put_method(c, "strftime", time_strftime);
    put_method(c, "__format__", time_format);
    put_method(c, "utcoffset", time_utcoffset);
    put_method(c, "tzname", time_tzname);
    put_method(c, "dst", time_dst);
    put_replace(c, time_replace);
    put_method(c, "__reduce_ex__", time_reduce_ex);
    put_method(c, "__reduce__", time_reduce);
    put_method(c, "__repr__", unary<time_repr_of, n_repr>);
    put_method(c, "__str__", unary<time_str_of, n_str>);
    put_method(c, "__hash__", hash_wrapper<time_hash>);
    put_richcompare<time_richcompare>(c);
    for (auto [name, get] : std::initializer_list<std::pair<const char*, Ref (*)(Obj)>>{
             {"hour", time_hour}, {"minute", time_minute}, {"second", time_second}, {"microsecond", time_microsecond},
             {"tzinfo", time_tzinfo}, {"fold", time_fold}})
        put_getset(c, name, get);

    c = t.datetime_;
    put_new(c, datetime_new);
    put_method(c, "now", datetime_now, Binding::ClassMethod);
    put_method(c, "utcnow", datetime_utcnow, Binding::ClassMethod);
    put_method(c, "fromtimestamp", datetime_fromtimestamp, Binding::ClassMethod);
    put_method(c, "utcfromtimestamp", datetime_utcfromtimestamp, Binding::ClassMethod);
    put_method(c, "strptime", datetime_strptime, Binding::ClassMethod);
    put_method(c, "combine", datetime_combine, Binding::ClassMethod);
    put_method(c, "fromisoformat", datetime_fromisoformat, Binding::ClassMethod);
    put_method(c, "date", datetime_getdate);
    put_method(c, "time", datetime_gettime);
    put_method(c, "timetz", datetime_gettimetz);
    put_method(c, "ctime", datetime_ctime);
    put_method(c, "timetuple", datetime_timetuple);
    put_method(c, "timestamp", datetime_timestamp);
    put_method(c, "utctimetuple", datetime_utctimetuple);
    put_method(c, "isoformat", datetime_isoformat);
    put_method(c, "utcoffset", datetime_utcoffset);
    put_method(c, "tzname", datetime_tzname);
    put_method(c, "dst", datetime_dst);
    put_replace(c, datetime_replace);
    put_method(c, "astimezone", datetime_astimezone);
    put_method(c, "__reduce_ex__", datetime_reduce_ex);
    put_method(c, "__reduce__", datetime_reduce);
    put_binary<datetime_add, n_add, n_radd>(c);
    put_binary<datetime_subtract, n_sub, n_rsub>(c);
    put_method(c, "__repr__", unary<datetime_repr_of, n_repr>);
    put_method(c, "__str__", unary<datetime_str_of, n_str>);
    put_method(c, "__hash__", hash_wrapper<datetime_hash>);
    put_richcompare<datetime_richcompare>(c);
    for (auto [name, get] : std::initializer_list<std::pair<const char*, Ref (*)(Obj)>>{
             {"hour", datetime_hour}, {"minute", datetime_minute}, {"second", datetime_second}, {"microsecond", datetime_microsecond},
             {"tzinfo", datetime_tzinfo}, {"fold", datetime_fold}})
        put_getset(c, name, get);

    // _PyDateTime_InitTypes: the singletons, then the class attributes
    zero_delta() = new_delta(0, 0, 0, false).release();
    incref(zero_delta());                        // static objects in the C: never let go
    utc_timezone() = create_timezone(zero_delta(), Obj{}).release();
    incref(utc_timezone());
    put_value(t.timedelta_, "resolution", new_delta(0, 0, 1, false));
    put_value(t.timedelta_, "min", new_delta(-MAX_DELTA_DAYS, 0, 0, false));
    put_value(t.timedelta_, "max", new_delta(MAX_DELTA_DAYS, 24 * 3600 - 1, 1000000 - 1, false));
    put_value(t.date_, "min", new_date(1, 1, 1));
    put_value(t.date_, "max", new_date(MAXYEAR, 12, 31));
    put_value(t.date_, "resolution", new_delta(1, 0, 0, false));
    put_value(t.time_, "min", new_time(0, 0, 0, 0, None(), 0));
    put_value(t.time_, "max", new_time(23, 59, 59, 999999, None(), 0));
    put_value(t.time_, "resolution", new_delta(0, 0, 1, false));
    put_value(t.datetime_, "min", new_datetime(1, 1, 1, 0, 0, 0, 0, None(), 0));
    put_value(t.datetime_, "max", new_datetime(MAXYEAR, 12, 31, 23, 59, 59, 999999, None(), 0));
    put_value(t.datetime_, "resolution", new_delta(0, 0, 1, false));
    put_value(t.timezone_, "utc", Ref::share(utc_timezone()));
    put_value(t.timezone_, "min", create_timezone_from_delta(-1, 60, 0, true));
    put_value(t.timezone_, "max", create_timezone_from_delta(0, (23 * 60 + 59) * 60, 0, false));
    for (ClassObject* k : {t.date_, t.datetime_, t.time_, t.timedelta_, t.tzinfo_, t.timezone_, t.isocalendar_date_}) finish_type(k);
    // each dict in CPython's order (RL-1194): type_ready's slot wrappers in slotdefs' order after __new__, then tp_methods,
    // tp_members and tp_getset in the C's tables, then __doc__, then what _PyDateTime_InitTypes adds (a spec's type: __module__ last)
    order_like_cpython(t.date_, {"__new__", "__repr__", "__hash__", "__str__", "__lt__", "__le__", "__eq__", "__ne__", "__gt__", "__ge__",
                       "__add__", "__radd__", "__sub__", "__rsub__", "fromtimestamp", "fromordinal", "fromisoformat", "fromisocalendar",
                       "strptime", "today", "ctime", "strftime", "__format__", "timetuple", "isocalendar", "isoformat", "isoweekday",
                       "toordinal", "weekday", "replace", "__replace__", "__reduce__", "year", "month", "day", "__doc__", "min", "max",
                       "resolution"});
    order_like_cpython(t.datetime_, {"__new__", "__repr__", "__hash__", "__str__", "__lt__", "__le__", "__eq__", "__ne__", "__gt__",
                       "__ge__", "__add__", "__radd__", "__sub__", "__rsub__", "now", "utcnow", "fromtimestamp", "utcfromtimestamp",
                       "strptime", "combine", "fromisoformat", "date", "time", "timetz", "ctime", "timetuple", "timestamp", "utctimetuple",
                       "isoformat", "utcoffset", "tzname", "dst", "replace", "__replace__", "astimezone", "__reduce_ex__", "__reduce__",
                       "hour", "minute", "second", "microsecond", "tzinfo", "fold", "__doc__", "min", "max", "resolution"});
    order_like_cpython(t.time_, {"__new__", "__repr__", "__hash__", "__str__", "__lt__", "__le__", "__eq__", "__ne__", "__gt__", "__ge__",
                       "fromisoformat", "strptime", "isoformat", "strftime", "__format__", "utcoffset", "tzname", "dst", "replace",
                       "__replace__", "__reduce_ex__", "__reduce__", "hour", "minute", "second", "microsecond", "tzinfo", "fold",
                       "__doc__", "min", "max", "resolution"});
    order_like_cpython(t.timedelta_, {"__new__", "__repr__", "__hash__", "__str__", "__lt__", "__le__", "__eq__", "__ne__", "__gt__",
                       "__ge__", "__add__", "__radd__", "__sub__", "__rsub__", "__mul__", "__rmul__", "__mod__", "__rmod__", "__divmod__",
                       "__rdivmod__", "__neg__", "__pos__", "__abs__", "__bool__", "__floordiv__", "__rfloordiv__", "__truediv__",
                       "__rtruediv__", "total_seconds", "__reduce__", "days", "seconds", "microseconds", "__doc__", "resolution", "min",
                       "max"});
    order_like_cpython(t.tzinfo_, {"__new__", "tzname", "utcoffset", "dst", "fromutc", "__reduce__", "__doc__"});
    order_like_cpython(t.timezone_, {"__new__", "__repr__", "__hash__", "__str__", "__lt__", "__le__", "__eq__", "__ne__", "__gt__",
                       "__ge__", "tzname", "utcoffset", "dst", "fromutc", "__getinitargs__", "__doc__", "utc", "min", "max"});
    order_like_cpython(t.isocalendar_date_, {"__new__", "__repr__", "__reduce__", "year", "week", "weekday", "__doc__", "__module__"});
}

}  // namespace

// ---- the runtime's ways in: the slots of an exact object of these kinds, as ops.cpp and core.cpp ask them ----

bool datetime_kind(Kind k) {
    return k == Kind::Delta || k == Kind::Date || k == Kind::DateTime || k == Kind::Time || k == Kind::TZInfo || k == Kind::TimeZone;
}
bool datetime_subclassable(const ClassObject* c) {   // a datetime type a class statement may derive from (Py_TPFLAGS_BASETYPE)
    const Types& t = types();
    return c != nullptr && (c == t.date_ || c == t.datetime_ || c == t.time_ || c == t.timedelta_ || c == t.tzinfo_);
}
ClassObject* datetime_builtin_of(Kind k) {       // the C type an object of the kind is one of
    const Types& t = types();
    switch (k) {
        case Kind::Delta: return t.timedelta_;
        case Kind::Date: return t.date_;
        case Kind::DateTime: return t.datetime_;
        case Kind::Time: return t.time_;
        case Kind::TZInfo: return t.tzinfo_;
        case Kind::TimeZone: return t.timezone_;
        default: return nullptr;
    }
}
namespace {
BinFn number_slot(Obj v, BinOp op) {             // the kind's nb_add, nb_subtract, ...; none where it has none
    if (!v.is_object()) return nullptr;
    switch (v.object()->kind) {
        case Kind::Delta:
            switch (op) {
                case BinOp::Add: return delta_add;
                case BinOp::Sub: return delta_subtract;
                case BinOp::Mul: return delta_multiply;
                case BinOp::Mod: return delta_remainder;
                case BinOp::FloorDiv: return delta_divide;
                case BinOp::TrueDiv: return delta_truedivide;
                default: return nullptr;
            }
        case Kind::Date:
            return op == BinOp::Add ? date_add : op == BinOp::Sub ? date_subtract : nullptr;
        case Kind::DateTime:
            return op == BinOp::Add ? datetime_add : op == BinOp::Sub ? datetime_subtract : nullptr;
        default: return nullptr;
    }
}
}  // namespace
// binary_op1's two slots for the exact objects of these kinds among two operands, the left's first, the right's when it is
// another; the other built-in's slot declines a datetime object. A program's subclass is not asked here: its side's slot is
// asked as its own (datetime_operand_slot, from ops.cpp's operand_method), after a reflected method of its class (RL-1189)
bool exact_datetime(Obj v) { return v.is_object() && datetime_kind(v.object()->kind) && !is_subclass_instance(v); }
Ref datetime_binary(BinOp op, Obj a, Obj b) {
    BinFn slotv = exact_datetime(a) ? number_slot(a, op) : nullptr;
    BinFn slotw = exact_datetime(b) ? number_slot(b, op) : nullptr;
    if (slotw == slotv) slotw = nullptr;
    if (slotv != nullptr) {
        Ref r = slotv(a, b);
        if (r.get() != Obj::of(NOTIMPLEMENTED)) return r;
    }
    if (slotw != nullptr) return slotw(a, b);
    return Ref::share(Obj::of(NOTIMPLEMENTED));
}
Ref datetime_operand_slot(BinOp op, Obj self, Obj other, bool reflected) {   // self's nb_* slot, self of these kinds
    BinFn slot = number_slot(self, op);
    if (slot == nullptr) return Ref::share(Obj::of(NOTIMPLEMENTED));
    return reflected ? slot(other, self) : slot(self, other);
}
Ref datetime_compare(CmpOp op, Obj a, Obj b) {   // tp_richcompare of a's kind
    switch (a.object()->kind) {
        case Kind::Delta: return delta_richcompare(a, b, op);
        case Kind::Date: return date_richcompare(a, b, op);
        case Kind::DateTime: return datetime_richcompare(a, b, op);
        case Kind::Time: return time_richcompare(a, b, op);
        case Kind::TimeZone: return timezone_richcompare(a, b, op);
        default: return Ref::share(Obj::of(NOTIMPLEMENTED));   // tzinfo: object's
    }
}
std::int64_t datetime_hash_of(Obj v) {           // tp_hash of the kind; tzinfo's is object's
    switch (v.object()->kind) {
        case Kind::Delta: return delta_hash(v);
        case Kind::Date: return date_hash(v);
        case Kind::DateTime: return datetime_hash(v);
        case Kind::Time: return time_hash(v);
        case Kind::TimeZone: return timezone_hash(v);
        default: return -1;
    }
}
bool datetime_truth(Obj v) { return v.object()->kind != Kind::Delta || delta_bool_of(v); }   // nb_bool: timedelta's alone

DeltaObject::DeltaObject(ClassObject* c) : Extensible(Kind::Delta, types().timedelta_, c) {}
DateObject::DateObject(ClassObject* c) : Extensible(Kind::Date, types().date_, c) {}
DateObject::DateObject(Kind k, ClassObject* type, ClassObject* c) : Extensible(k, type, c) {}
DateTimeObject::DateTimeObject(ClassObject* c) : DateObject(Kind::DateTime, types().datetime_, c) {}
TimeObject::TimeObject(ClassObject* c) : Extensible(Kind::Time, types().time_, c) {}
TZInfoObject::TZInfoObject(ClassObject* c) : Extensible(Kind::TZInfo, types().tzinfo_, c) {}
TimeZoneObject::TimeZoneObject(ClassObject* c) : Extensible(Kind::TimeZone, types().timezone_, c) {}

void fill_datetime(Module* m) {                  // _datetime_exec: the types, the constants, UTC and the capsule, in the C's order
    make_types();
    const Types& t = types();
    Dict* d = m->dict;
    for (ClassObject* c : {t.date_, t.datetime_, t.time_, t.timedelta_, t.tzinfo_, t.timezone_}) dict_set(d, Obj::of(intern(c->name.substr(9))), Obj::of(c));
    dict_set(d, Obj::of(BELLA_NAME("MINYEAR")), Obj::small(MINYEAR));
    dict_set(d, Obj::of(BELLA_NAME("MAXYEAR")), Obj::small(MAXYEAR));
    dict_set(d, Obj::of(BELLA_NAME("UTC")), utc_timezone());
    Ref capsule = capsule_new("datetime.datetime_CAPI");
    dict_set(d, Obj::of(BELLA_NAME("datetime_CAPI")), capsule.get());
    if (Obj doc = cpython_doc("_datetime"); doc != None()) dict_set(d, Obj::of(BELLA_NAME("__doc__")), doc);
}

}  // namespace bella
