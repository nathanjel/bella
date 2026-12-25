// Linux selectmodule.c and clinic/selectmodule.c.h (CPython 3.15.2).
#include "bella/runtime.hpp"

#include <algorithm>
#include <cerrno>
#include <climits>
#include <cmath>
#include <cstring>
#include <ctime>
#include <memory>
#include <poll.h>
#include <sys/epoll.h>
#include <sys/select.h>
#include <unistd.h>

namespace bella {
namespace {

[[noreturn]] void os_error(int code) {            // PyErr_SetFromErrno
    if (code == EINTR) check_signals();
    Ref number = int_from_i64(code), text = str_new(code ? std::strerror(code) : "Error");
    Ref exc = invoke(Obj::of(exception_class("OSError")), {number.get(), text.get()});
    raise(exc.get());
}

int as_c_int(Obj value) {
    Ref i = is_int(value) ? Ref::share(value) : int_index_of(value);
    std::int64_t n;
    if (!int_fits_i64(i.get(), n) || n < INT_MIN || n > INT_MAX)
        raise_new("OverflowError", "Python int too large to convert to C int");
    return static_cast<int>(n);
}

int descriptor(Obj value) {                      // Objects/fileobject.c: PyObject_AsFileDescriptor
    int fd;
    if (is_int(value)) {
        if (type_of(value) == types().bool_) warn_ex("RuntimeWarning", "bool is used as a file descriptor");
        fd = as_c_int(value);
    } else {
        Ref method = optional_getattr(value, BELLA_NAME("fileno"));
        if (method.get().is_unset()) raise_new("TypeError", "argument must be an int, or have a fileno() method.");
        Ref result = invoke(method.get(), {});
        method = Ref{};
        if (!is_int(result.get()))
            raise_new("TypeError", fully_qualified_name(type_of(value)) + ".fileno() must return an int, not " +
                                   fully_qualified_name(type_of(result.get())));
        fd = as_c_int(result.get());
    }
    if (fd < 0) raise_new("ValueError", "file descriptor cannot be a negative integer (" + std::to_string(fd) + ")");
    return fd;
}

// Python/pytime.c: pytime_from_object, ROUND_TIMEOUT (away from zero). Test for an
// index first, even on a float subclass. Keep a single absolute deadline across EINTR.
using Time = std::int64_t;
constexpr Time second = 1000000000;
constexpr Time millisecond = 1000000;
[[noreturn]] void time_overflow() { raise_new("OverflowError", "timestamp out of range for C PyTime_t"); }

}  // namespace

Time pytime_nanoseconds(Obj value, Time unit) {
    if (is_int(value) || !type_lookup(type_of(value), BELLA_NAME("__index__")).is_unset()) {
        Time n, ns;
        try {
            Ref i = is_int(value) ? Ref::share(value) : int_index_of(value);
            if (!int_fits_i64(i.get(), n)) time_overflow();
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("OverflowError"))) rethrow(e);
            time_overflow();
        }
        if (__builtin_mul_overflow(n, unit, &ns)) time_overflow();
        return ns;
    }
    double d = float_as_double(value);
    if (std::isnan(d)) raise_new("ValueError", "Invalid value NaN (not a number)");
    d *= static_cast<double>(unit);
    d = d < 0 ? std::floor(d) : std::ceil(d);
    if (!(d >= -0x1p63 && d < 0x1p63)) time_overflow();
    return static_cast<Time>(d);
}

namespace {
Time timeout_ns(Obj timeout, Time unit) {
    try {
        return pytime_nanoseconds(timeout, unit);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        raise_new("TypeError", "timeout must be a real number or None, not " + fully_qualified_name(type_of(timeout)));
    }
}

Time monotonic() {
    timespec ts{};
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0;
    return ts.tv_sec * second + ts.tv_nsec;
}
Time deadline_after(Time ns) {
    Time end;
    return __builtin_add_overflow(monotonic(), ns, &end) ? INT64_MAX : end;
}
timeval as_timeval(Time ns) {                    // _PyTime_AsTimeval, nonnegative, ceiling to us
    Time us = ns / 1000 + (ns % 1000 != 0);
    return {us / 1000000, us % 1000000};
}

struct FileSet {
    fd_set bits;
    struct Entry { Ref obj; int fd; };
    std::vector<Entry> entries;

    int seq2set(Obj seq) {
        FD_ZERO(&bits);
        Ref fast = sequence_fast(seq, "arguments 1-3 must be sequences");
        auto& items = is_kind(fast.get(), Kind::List) ? static_cast<List*>(fast.get().object())->items
                                                       : static_cast<Tuple*>(fast.get().object())->items;
        int highest = -1;
        for (std::size_t i = 0; i < items.size(); ++i) {
            Ref item = Ref::share(items[i]);      // fileno can mutate the list, even drop this item
            int fd = descriptor(item.get());
            if (fd >= FD_SETSIZE) raise_new("ValueError", "filedescriptor out of range in select()");
            highest = std::max(highest, fd);
            FD_SET(fd, &bits);
            if (entries.size() >= FD_SETSIZE) raise_new("ValueError", "too many file descriptors in select()");
            entries.push_back({std::move(item), fd});
        }
        return highest + 1;
    }
    Ref set2list() {
        Ref ready = list_new({});
        for (auto& entry : entries) {
            if (FD_ISSET(entry.fd, &bits)) {
                list_append(ready.get(), entry.obj.get());
                entry.obj = Ref{};
            }
        }
        return ready;
    }
    void reap() {
        for (auto& entry : entries) entry.obj = Ref{};
    }
};
struct SelectSets {
    FileSet read, write, except;
    ~SelectSets() { read.reap(); write.reap(); except.reap(); }
};

Ref select_select(Obj, Args a) {
    clinic(a, "select", "select.select", 3, 4);
    Obj timeout = a.npos == 4 ? a.pos(3) : None();
    Time ns = 0;
    timeval tv{}, *tvp = nullptr;
    if (timeout != None()) {
        ns = timeout_ns(timeout, second);
        if (ns < 0) raise_new("ValueError", "timeout must be non-negative");
        tv = as_timeval(ns);
        tvp = &tv;
    }

    SelectSets sets;
    int imax = sets.read.seq2set(a.pos(0));
    int omax = sets.write.seq2set(a.pos(1));
    int emax = sets.except.seq2set(a.pos(2));
    int nfds = std::max({imax, omax, emax});
    Time end = tvp ? deadline_after(ns) : 0;
    for (;;) {
        errno = 0;
        int n = ::select(nfds, imax ? &sets.read.bits : nullptr, omax ? &sets.write.bits : nullptr,
                         emax ? &sets.except.bits : nullptr, tvp);
        if (errno != EINTR) {
            if (n < 0) os_error(errno);
            break;
        }
        check_signals();
        if (tvp) {
            ns = end - monotonic();
            if (ns < 0) {                        // bpo-35310: select left the original sets intact
                FD_ZERO(&sets.read.bits);
                FD_ZERO(&sets.write.bits);
                FD_ZERO(&sets.except.bits);
                break;
            }
            tv = as_timeval(ns);
        }
    }
    Ref read = sets.read.set2list(), write = sets.write.set2list(), except = sets.except.set2list();
    return tuple_new({read.get(), write.get(), except.get()});
}

// select.poll is a factory. Its result has a private, immutable type. The dict
// contains only exact ints and cannot form cycles (pollObject has no tp_traverse).
struct Poll : Object {
    Ref registrations = dict_new();
    std::vector<pollfd> ufds;
    bool current = false;
    bool running = false;
    explicit Poll(ClassObject* type) : Object(Kind::Poll) { cls = type; }
    Dict* dict() const { return static_cast<Dict*>(registrations.get().object()); }

    void update() {                              // update_ufd_array, PyDict_Next order
        ufds.clear();
        ufds.reserve(dict()->used);
        for (auto& entry : dict()->entries) {
            if (!entry.key.is_unset())
                ufds.push_back({static_cast<int>(entry.key.small_value()), static_cast<short>(entry.value.small_value()), 0});
        }
        current = true;
    }
};

unsigned short event_mask(Obj value) {           // _PyLong_UnsignedShort_Converter
    Ref i = int_index_of(value);
    if (int_is_negative(i.get())) raise_new("ValueError", "Cannot convert negative int");
    std::int64_t n;
    if (!int_fits_i64(i.get(), n) || n > USHRT_MAX) raise_new("OverflowError", "Python int too large for C unsigned short");
    return static_cast<unsigned short>(n);
}

Ref poll_set(Obj self, Args a, bool modify) {
    if (modify) clinic(a, "modify", "poll.modify", 2, 2);
    else clinic(a, "register", "poll.register", 1, 2);
    Obj key = Obj::small(descriptor(a.pos(0)));
    unsigned short mask = a.npos == 2 ? event_mask(a.pos(1)) : POLLIN | POLLPRI | POLLOUT;
    auto* p = static_cast<Poll*>(self.object());
    if (modify && dict_get(p->dict(), key).is_unset()) {
        errno = ENOENT;                           // poll_modify sets it: epoll.fromfd of a number below -1 reports the errno it finds (A135-1)
        os_error(ENOENT);
    }
    dict_set(p->dict(), key, Obj::small(mask));
    p->current = false;
    return none_ref();
}
Ref poll_register(Obj self, Args a) { return poll_set(self, a, false); }
Ref poll_modify(Obj self, Args a) { return poll_set(self, a, true); }
Ref poll_unregister(Obj self, Args a) {
    onearg(a, "poll.unregister");
    Obj key = Obj::small(descriptor(a.pos(0)));
    auto* p = static_cast<Poll*>(self.object());
    if (!dict_del(p->dict(), key)) {
        Ref exc = invoke(Obj::of(exception_class("KeyError")), {key});
        raise(exc.get());
    }
    p->current = false;
    return none_ref();
}

void add_event(Obj result, int fd, std::uint32_t events) {
    Ref pair = tuple_new({Obj::small(fd), Obj::small(events)});
    list_append(result, pair.get());
}

Ref poll_poll(Obj self, Args a) {
    clinic(a, "poll", "poll.poll", 0, 1);
    auto* p = static_cast<Poll*>(self.object());
    Time ns = a.npos && a.pos(0) != None() ? timeout_ns(a.pos(0), millisecond) : -1;
    Time end = ns >= 0 ? deadline_after(ns) : 0;
    if (p->running) raise_new("RuntimeError", "concurrent poll() invocation");
    if (!p->current) p->update();
    int n;
    {
        // A signal handler can re-enter even on one thread. Keep this snapshot
        // through every retry, and clear the flag even if the handler raises.
        struct Done {
            Poll* p;
            ~Done() { p->running = false; }
        } done{p};
        p->running = true;
        for (;;) {
            timespec ts{ns / second, ns % second};
            errno = 0;
            n = ppoll(p->ufds.data(), p->ufds.size(), ns < 0 ? nullptr : &ts, nullptr);
            if (errno != EINTR) break;
            check_signals();
            if (ns >= 0 && (ns = end - monotonic()) < 0) {
                n = 0;
                break;
            }
        }
    }
    if (n < 0) os_error(errno);
    Ref ready = list_new({});
    for (auto& entry : p->ufds) {
        if (n == 0) break;
        if (!entry.revents) continue;
        add_event(ready.get(), entry.fd, entry.revents & 0xffff);
        --n;
    }
    return ready;
}

void method(ClassObject* c, const char* name, NativeFn fn, Binding binding = Binding::Method) {
    auto* f = new Builtin(name, fn, Obj{}, binding);
    f->owner = c;
    if (cpython_attribute_kind(c, name) == "wrapper_descriptor") f->cls = types().wrapper_descriptor;
    f->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(f));
}

void finish_type(ClassObject* c) {
    c->name_prefix = 7;                          // "select."
    c->qualname = c->name.substr(c->name_prefix);
    c->attrs.set(BELLA_NAME("__doc__"), None());
    c->attrs.set(BELLA_NAME("__module__"), Obj::of(BELLA_NAME("select")));
    present_builtin_class(c);
}

void make_poll_type() {
    destroyer(Kind::Poll) = [](Object* o) { detail::free_object(static_cast<Poll*>(o)); };
    ClassObject* c = builtin_type("select.poll", {types().object});
    c->disallow_instantiation = true;
    method(c, "register", poll_register);
    method(c, "modify", poll_modify);
    method(c, "unregister", poll_unregister);
    method(c, "poll", poll_poll);
    finish_type(c);
}
Ref select_poll(Obj, Args a) {
    noargs(a, "select.poll");
    return own(new Poll(builtin_class("select.poll")));
}

// pyEpoll_Object owns its descriptor, including one passed to fromfd.
struct Epoll : Object {
    int fd = -1;
    explicit Epoll(ClassObject* type) : Object(Kind::Epoll) { cls = type; }
    int close_fd() {
        if (fd >= 0 && ::close(std::exchange(fd, -1)) < 0) return errno;
        return 0;
    }
    ~Epoll() { close_fd(); }
    void check_open() const {
        if (fd < 0) raise_new("ValueError", "I/O operation on closed epoll object");
    }
};

Ref new_epoll(ClassObject* type, int fd) {
    auto* ep = new Epoll(type);
    Ref obj = own(ep);
    ep->fd = fd == -1 ? epoll_create1(EPOLL_CLOEXEC) : fd;
    if (ep->fd < 0) os_error(errno);
    return obj;
}

// All the keyword-taking signatures in selectmodule.c have at most two
// arguments. The positional fast path is _PyArg_UnpackKeywords' own.
struct Parameters {
    Ref keep;
    Obj values[2]{};
    Parameters(Args a, const char* name, std::initializer_list<const char*> names, std::size_t required) {
        if (!a.nkw && a.npos >= required && a.npos <= names.size()) {
            for (std::size_t i = 0; i < a.npos; ++i) values[i] = a.pos(i);
        } else {
            keep = clinic_unpack(name, names, 0, required, names.size(), a);
            const auto& items = static_cast<List*>(keep.get().object())->items;
            for (std::size_t i = 0; i < items.size(); ++i)
                if (items[i] != absent()) values[i] = items[i];
        }
    }
    int integer(int i, int fallback) const { return values[i].is_unset() ? fallback : as_c_int(values[i]); }
};

Ref epoll_new(Obj, Args a) {
    ClassObject* type = new_wrapper_class(a, builtin_class("select.epoll"));
    Parameters args({a.data + 1, a.npos - 1, a.kwnames, a.nkw}, "epoll", {"sizehint", "flags"}, 0);
    int hint = args.integer(0, -1), flags = args.integer(1, 0);
    if (hint != -1 && hint <= 0) raise_new("ValueError", "negative sizehint");
    if (flags && flags != EPOLL_CLOEXEC) raise_new("OSError", "invalid flags");
    return new_epoll(type, -1);
}
Ref epoll_fromfd(Obj cls, Args a) {
    onearg(a, "epoll.fromfd");
    return new_epoll(static_cast<ClassObject*>(cls.object()), as_c_int(a.pos(0)));
}
Ref epoll_close(Obj self, Args a) {
    noargs(a, "epoll.close");
    if (int err = static_cast<Epoll*>(self.object())->close_fd()) os_error(err);
    return none_ref();
}
Ref epoll_closed(Obj self) {
    return Ref::steal(boolean(static_cast<Epoll*>(self.object())->fd < 0));
}
Ref epoll_fileno(Obj self, Args a) {
    noargs(a, "epoll.fileno");
    auto* ep = static_cast<Epoll*>(self.object());
    ep->check_open();
    return int_from_i64(ep->fd);
}
Ref epoll_enter(Obj self, Args a) {
    noargs(a, "epoll.__enter__");
    static_cast<Epoll*>(self.object())->check_open();
    return Ref::share(self);
}
Ref epoll_exit(Obj self, Args a) {
    clinic(a, "__exit__", "epoll.__exit__", 0, 3);
    Ref close = getattr(self, BELLA_NAME("close"));
    return invoke(close.get(), {});
}

std::uint32_t epoll_mask(Obj value) {             // clinic's unsigned_int(bitwise=True)
    Ref i = int_index_of(value);
    bool negative;
    std::vector<std::uint64_t> words;
    int_words(i.get(), negative, words);
    std::uint64_t low = words.empty() ? 0 : words[0];
    if (words.size() > 1 || low > (negative ? 0x80000000u : UINT32_MAX))
        warn_ex("DeprecationWarning", "integer value out of range");
    return static_cast<std::uint32_t>(negative ? -low : low);
}
Ref epoll_ctl_impl(Obj self, int op, const Parameters& args) {
    int fd = descriptor(args.values[0]);
    epoll_event event{};
    if (op != EPOLL_CTL_DEL) {
        event.events = args.values[1].is_unset() ? EPOLLIN | EPOLLPRI | EPOLLOUT : epoll_mask(args.values[1]);
        event.data.fd = fd;
    }
    auto* ep = static_cast<Epoll*>(self.object());
    ep->check_open();                            // after both conversions, which can close the object
    if (epoll_ctl(ep->fd, op, fd, &event) < 0) os_error(errno);
    return none_ref();
}
Ref epoll_register(Obj self, Args a) {
    return epoll_ctl_impl(self, EPOLL_CTL_ADD, {a, "register", {"fd", "eventmask"}, 1});
}
Ref epoll_modify(Obj self, Args a) {
    return epoll_ctl_impl(self, EPOLL_CTL_MOD, {a, "modify", {"fd", "eventmask"}, 2});
}
Ref epoll_unregister(Obj self, Args a) {
    return epoll_ctl_impl(self, EPOLL_CTL_DEL, {a, "unregister", {"fd"}, 1});
}

int epoll_ms(Time ns) {                          // _PyTime_AsMilliseconds, ROUND_CEILING
    Time ms = ns / millisecond + (ns % millisecond > 0);
    if (ms < INT_MIN || ms > INT_MAX) raise_new("OverflowError", "timeout is too large");
    return ms < 0 ? -1 : static_cast<int>(ms);
}
Ref epoll_poll(Obj self, Args a) {
    Parameters args(a, "poll", {"timeout", "maxevents"}, 0);
    int maxevents = args.integer(1, -1);
    auto* ep = static_cast<Epoll*>(self.object());
    ep->check_open();
    Obj timeout = args.values[0];
    int ms = -1;
    Time ns = -1, end = 0;
    if (!timeout.is_unset() && timeout != None()) {
        ns = timeout_ns(timeout, second);
        ms = epoll_ms(ns);
        if (ns >= 0) end = deadline_after(ns);
    }
    if (maxevents == -1) maxevents = FD_SETSIZE - 1;
    else if (maxevents < 1)
        raise_new("ValueError", "maxevents must be greater than 0, got " + std::to_string(maxevents));

    auto events = std::make_unique_for_overwrite<epoll_event[]>(maxevents);
    int n;
    for (;;) {
        errno = 0;
        n = epoll_wait(ep->fd, events.get(), maxevents, ms);
        if (errno != EINTR) break;
        check_signals();
        if (ns >= 0) {
            ns = end - monotonic();
            if (ns < 0) {
                n = 0;
                break;
            }
            ms = epoll_ms(ns);
        }
    }
    if (n < 0) os_error(errno);
    Ref ready = list_new({});
    for (int i = 0; i < n; ++i) add_event(ready.get(), events[i].data.fd, events[i].events);
    return ready;
}

ClassObject* make_epoll_type() {
    destroyer(Kind::Epoll) = [](Object* o) { detail::free_object(static_cast<Epoll*>(o)); };
    ClassObject* c = builtin_type("select.epoll", {types().object});
    auto* make = new Builtin("__new__", epoll_new, Obj::of(c));
    make->owner = c;
    make->flags |= IMMORTAL;
    c->attrs.set(BELLA_NAME("__new__"), Obj::of(make));
    method(c, "__getattribute__", object_getattribute);
    method(c, "fromfd", epoll_fromfd, Binding::ClassMethod);
    method(c, "close", epoll_close);
    method(c, "fileno", epoll_fileno);
    method(c, "modify", epoll_modify);
    method(c, "register", epoll_register);
    method(c, "unregister", epoll_unregister);
    method(c, "poll", epoll_poll);
    method(c, "__enter__", epoll_enter);
    method(c, "__exit__", epoll_exit);
    c->attrs.set(BELLA_NAME("closed"), Obj::of(new GetSet("closed", c, epoll_closed, nullptr)));
    finish_type(c);
    return c;
}

}  // namespace

std::size_t select_object_size(const Object* o) {
    if (o->kind == Kind::Epoll) return sizeof(Epoll);
    return sizeof(Poll) + static_cast<const Poll*>(o)->ufds.capacity() * sizeof(pollfd);
}

void fill_select(Module* m) {
    make_poll_type();
    Dict* d = m->dict;
    dict_set(d, Obj::of(BELLA_NAME("__doc__")), cpython_doc("select"));
    dict_set(d, Obj::of(BELLA_NAME("error")), Obj::of(exception_class("OSError")));
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"select", select_select}, {"poll", select_poll}}) {
        Ref f = own(new Builtin(name, fn));
        dict_set(d, Obj::of(intern(name)), f.get());
    }
    dict_set(d, Obj::of(BELLA_NAME("epoll")), Obj::of(make_epoll_type()));
#define ADD_INT(value) dict_set(d, Obj::of(BELLA_NAME(#value)), Obj::small(value))
    ADD_INT(PIPE_BUF);
    ADD_INT(POLLIN);
    ADD_INT(POLLPRI);
    ADD_INT(POLLOUT);
    ADD_INT(POLLERR);
    ADD_INT(POLLHUP);
    ADD_INT(POLLNVAL);
    ADD_INT(POLLRDNORM);
    ADD_INT(POLLRDBAND);
    ADD_INT(POLLWRNORM);
    ADD_INT(POLLWRBAND);
    ADD_INT(POLLMSG);
    ADD_INT(POLLRDHUP);
    ADD_INT(EPOLLIN);
    ADD_INT(EPOLLOUT);
    ADD_INT(EPOLLPRI);
    ADD_INT(EPOLLERR);
    ADD_INT(EPOLLHUP);
    ADD_INT(EPOLLRDHUP);
    ADD_INT(EPOLLET);
    ADD_INT(EPOLLONESHOT);
    ADD_INT(EPOLLRDNORM);
    ADD_INT(EPOLLRDBAND);
    ADD_INT(EPOLLWRNORM);
    ADD_INT(EPOLLWRBAND);
    ADD_INT(EPOLLMSG);
    ADD_INT(EPOLLWAKEUP);
    ADD_INT(EPOLL_CLOEXEC);
#undef ADD_INT
}

}  // namespace bella
