// The Linux clocks of Modules/timemodule.c and Python/pytime.c.
#include "bella/runtime.hpp"

#include <algorithm>
#include <cerrno>
#include <cstring>
#include <ctime>
#include <sys/resource.h>
#include <sys/times.h>
#include <unistd.h>

namespace bella {
namespace {
using Time = std::int64_t;
constexpr Time second = 1000000000;

// _PyTime_FromTimespec / _PyTime_FromTimeval: the multiplication and
// addition each have to fit in PyTime_t.
Time from_parts(Time seconds, Time ns) {
    Time t;
    if (__builtin_mul_overflow(seconds, second, &t) || __builtin_add_overflow(t, ns, &t))
        raise_new("OverflowError", "timestamp out of range for C PyTime_t");
    return t;
}

// _PyTimeFraction_Mul for times() and clock(). The intermediate product
// fits in 128 bits. The C's multiplication saturates on overflow.
Time from_ticks(clock_t ticks, long frequency) {
    __int128 ns = static_cast<__int128>(ticks) * second / frequency;
    return static_cast<Time>(std::clamp<__int128>(ns, INT64_MIN, INT64_MAX));
}

// py_process_time ignores a failed clock_gettime and tries these in order.
Time process_fallback() {
    rusage usage{};
    if (getrusage(RUSAGE_SELF, &usage) == 0) {
        Time user = from_parts(usage.ru_utime.tv_sec, usage.ru_utime.tv_usec * 1000);
        Time system = from_parts(usage.ru_stime.tv_sec, usage.ru_stime.tv_usec * 1000);
        return user + system;
    }
    tms process{};
    if (times(&process) != static_cast<clock_t>(-1)) {
        long frequency = sysconf(_SC_CLK_TCK);
        if (frequency <= 0) raise_new("RuntimeError", "cannot read ticks_per_second");
        return from_ticks(process.tms_utime, frequency) + from_ticks(process.tms_stime, frequency);
    }
    clock_t ticks = clock();
    if (ticks == static_cast<clock_t>(-1))
        raise_new("RuntimeError", "the processor time used is not available or its value cannot be represented");
    return from_ticks(ticks, CLOCKS_PER_SEC);
}

Time read_clock(clockid_t id) {
    timespec ts;
    if (clock_gettime(id, &ts) == 0) return from_parts(ts.tv_sec, ts.tv_nsec);
    if (id == CLOCK_PROCESS_CPUTIME_ID) return process_fallback();
    int code = errno;
    if (code == EINTR) check_signals();
    Ref number = int_from_i64(code), text = str_new(code ? std::strerror(code) : "Error");
    Ref exc = invoke(Obj::of(exception_class("OSError")), {number.get(), text.get()});
    raise(exc.get());
}

Ref reading(Args a, const char* name, clockid_t id, bool nanoseconds) {
    if (a.npos || a.nkw) noargs(a, name);
    Time ns = read_clock(id);
    if (nanoseconds) return int_from_i64(ns);
    // PyTime_AsSecondsDouble: avoid rounding an integral number of seconds.
    if (ns % second == 0) return float_ref(static_cast<double>(ns / second));
    volatile double d = static_cast<double>(ns);
    d = d / 1e9;
    return float_ref(d);
}
}  // namespace

Ref time_time(Obj, Args a) { return reading(a, "time.time", CLOCK_REALTIME, false); }
Ref time_time_ns(Obj, Args a) { return reading(a, "time.time_ns", CLOCK_REALTIME, true); }
Ref time_monotonic(Obj, Args a) { return reading(a, "time.monotonic", CLOCK_MONOTONIC, false); }
Ref time_monotonic_ns(Obj, Args a) { return reading(a, "time.monotonic_ns", CLOCK_MONOTONIC, true); }
Ref time_perf_counter(Obj, Args a) { return reading(a, "time.perf_counter", CLOCK_MONOTONIC, false); }
Ref time_perf_counter_ns(Obj, Args a) { return reading(a, "time.perf_counter_ns", CLOCK_MONOTONIC, true); }
Ref time_process_time(Obj, Args a) { return reading(a, "time.process_time", CLOCK_PROCESS_CPUTIME_ID, false); }
Ref time_process_time_ns(Obj, Args a) { return reading(a, "time.process_time_ns", CLOCK_PROCESS_CPUTIME_ID, true); }
Ref time_thread_time(Obj, Args a) { return reading(a, "time.thread_time", CLOCK_THREAD_CPUTIME_ID, false); }
Ref time_thread_time_ns(Obj, Args a) { return reading(a, "time.thread_time_ns", CLOCK_THREAD_CPUTIME_ID, true); }
}  // namespace bella
