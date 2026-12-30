// Linux Modules/socketmodule.c and clinic/socketmodule.c.h, CPython 3.15.2.
#include "bella/runtime.hpp"

#include <algorithm>
#include <cerrno>
#include <climits>
#include <ctime>
#include <functional>
#include <memory>
#include <optional>
#include <arpa/inet.h>
#include <linux/can.h>
#include <linux/if_alg.h>
#include <linux/netlink.h>
#include <linux/tipc.h>
#include <netdb.h>
#include <netinet/in.h>
#include <net/if.h>
#include <netpacket/packet.h>
#include <poll.h>
#include <cstring>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <linux/vm_sockets.h>
#include <unistd.h>

namespace bella {
int format_i(Obj v);  // getargs.c i, ops.cpp
Ref fs_converter(Obj arg);  // PyUnicode_FSConverter, io.cpp
namespace {
using Time = std::int64_t;
constexpr Time second = 1000000000;
Time default_timeout = -1;  // module state, in nanoseconds

// A callable borrowed for the span of one call, as C++26's std::function_ref: the developer-machine
// build is C++23, whose library does not have it. The callable is an object, never a plain function.
template <class Signature>
class FunctionRef;
template <class R, class... A>
class FunctionRef<R(A...)> {
    void* target_;
    R (*call_)(void*, A...);

public:
    template <class F>
        requires(!std::is_same_v<std::remove_cvref_t<F>, FunctionRef>)
    FunctionRef(F&& f) noexcept
        : target_(const_cast<void*>(static_cast<const void*>(std::addressof(f)))),
          call_([](void* target, A... args) -> R {
              return (*static_cast<std::remove_reference_t<F>*>(target))(std::forward<A>(args)...);
          }) {}
    R operator()(A... args) const { return call_(target_, std::forward<A>(args)...); }
};

struct Socket : Extensible {
    int fd = -1, family = 0, type = 0, proto = 0;
    Time timeout = -second;
    explicit Socket(ClassObject* c) : Extensible(Kind::Socket, builtin_class("_socket.socket"), c, true) {}
};
Socket* sock(Obj self) { return static_cast<Socket*>(self.object()); }

[[noreturn]] void os_error(int code) {
    if (code == EINTR) check_signals();
    Ref number = int_from_i64(code), text = code ? strerror_text(code) : str_new("Error");
    Ref exc = invoke(Obj::of(exception_class("OSError")), {number.get(), text.get()});
    raise(exc.get());
}

int descriptor(Obj v) {                          // PyLong_AsSocket_t casts a C long to SOCKET_T
    Ref i = int_index_of(v);
    std::int64_t x;
    if (!int_fits_i64(i.get(), x)) raise_new("OverflowError", "Python int too large to convert to C long");
    return static_cast<int>(x);
}
Time parse_timeout(Obj v) {
    if (v == None()) return -second;
    Time ns = pytime_nanoseconds(v, second);
    if (ns < 0) raise_new("ValueError", "Timeout value out of range");
    return ns;
}
Ref as_seconds(Time ns) {
    if (ns < 0) return none_ref();
    return float_ref(ns % second == 0 ? static_cast<double>(ns / second) : static_cast<double>(ns) / second);
}
Ref get_default(Obj, Args a) {
    noargs(a, "_socket.getdefaulttimeout");
    return as_seconds(default_timeout);
}
Ref set_default(Obj, Args a) {
    onearg(a, "_socket.setdefaulttimeout");
    default_timeout = parse_timeout(a.pos(0));
    return none_ref();
}
void set_mode(Socket* s, Time timeout) {
    s->timeout = timeout;
    int nonblocking = timeout >= 0;
    if (ioctl(s->fd, FIONBIO, &nonblocking) < 0) os_error(errno);
}
Ref set_timeout(Obj self, Args a) {
    onearg(a, "socket.settimeout");
    set_mode(sock(self), parse_timeout(a.pos(0)));
    return none_ref();
}
Ref set_blocking(Obj self, Args a) {
    onearg(a, "socket.setblocking");
    set_mode(sock(self), truth(a.pos(0)) ? -second : 0);
    return none_ref();
}
Ref get_blocking(Obj self, Args a) {
    noargs(a, "socket.getblocking");
    return Ref::steal(boolean(sock(self)->timeout != 0));
}
Ref get_timeout(Obj self, Args a) {
    noargs(a, "socket.gettimeout");
    return as_seconds(sock(self)->timeout);
}

void init_socket(Socket* s, int fd, int family, int type, int proto) {
    s->fd = fd;
    s->family = family;
    s->type = type & ~(SOCK_NONBLOCK | SOCK_CLOEXEC);
    s->proto = proto;
    s->timeout = type & SOCK_NONBLOCK ? 0 : default_timeout;
    if (!(type & SOCK_NONBLOCK) && s->timeout >= 0) set_mode(s, s->timeout);
}
Ref socket_new(Obj self, Args a) {
    return own(new Socket(new_wrapper_class(a, static_cast<ClassObject*>(self.object()))));
}
int option(int fd, int key, int level = SOL_SOCKET) {
    int result = 0;
    socklen_t len = sizeof(result);
    if (::getsockopt(fd, level, key, &result, &len) < 0) os_error(errno);
    return result;
}
Ref socket_init(Obj self, Args a) {
    Ref bound = clinic_unpack("socket", {"family", "type", "proto", "fileno"}, 0, 0, 4, a);
    auto& args = static_cast<List*>(bound.get().object())->items;
    int family = args[0] == absent() ? -1 : c_int_arg(args[0]);
    int type = args[1] == absent() ? -1 : c_int_arg(args[1]);
    int proto = args[2] == absent() ? -1 : c_int_arg(args[2]);
    int fd;
    if (args[3] != absent() && args[3] != None()) {
        fd = descriptor(args[3]);
        if (fd < 0) raise_new("ValueError", "negative file descriptor");
        sockaddr_storage addr{};
        socklen_t len = sizeof(addr);
        if (::getsockname(fd, reinterpret_cast<sockaddr*>(&addr), &len) == 0) {
            if (family == -1) family = addr.ss_family;
        } else if (family == -1 || errno == EBADF || errno == ENOTSOCK) os_error(errno);
        if (type == -1) type = option(fd, SO_TYPE);
        if (proto == -1) proto = option(fd, SO_PROTOCOL);
    } else {
        if (family == -1) family = AF_INET;
        if (type == -1) type = SOCK_STREAM;
        if (proto == -1) proto = 0;
        fd = ::socket(family, type | SOCK_CLOEXEC, proto);
        if (fd < 0) os_error(errno);
    }
    try {
        init_socket(sock(self), fd, family, type, proto);
    } catch (...) {
        ::close(std::exchange(sock(self)->fd, -1));
        throw;
    }
    return none_ref();
}
// PyArg_ParseTuple, used by socketpair and the older methods.
void tuple_args(Args a, const std::string& name, std::size_t lo, std::size_t hi) {
    if (a.nkw) raise_new("TypeError", name + "() takes no keyword arguments");
    if (a.npos >= lo && a.npos <= hi) return;
    auto count = a.npos < lo ? lo : hi;
    auto bound = lo == hi ? "exactly " : a.npos < lo ? "at least " : "at most ";
    raise_new("TypeError", name + "() takes " + bound + std::to_string(count) +
                           (count == 1 ? " argument (" : " arguments (") + std::to_string(a.npos) + " given)");
}
Ref pair(Obj, Args a) {
    tuple_args(a, "socketpair", 0, 3);
    int family = a.npos ? format_i(a.pos(0)) : AF_UNIX;
    int type = a.npos >= 2 ? format_i(a.pos(1)) : SOCK_STREAM;
    int proto = a.npos >= 3 ? format_i(a.pos(2)) : 0;
    int fds[2];
    if (::socketpair(family, type | SOCK_CLOEXEC, proto, fds) < 0) os_error(errno);
    Ref ends[2];
    try {
        for (int i = 0; i < 2; ++i) {
            ends[i] = own(new Socket(builtin_class("_socket.socket")));
            init_socket(sock(ends[i].get()), fds[i], family, type, proto);
        }
        return tuple_new({ends[0].get(), ends[1].get()});
    } catch (...) {
        for (int i = 0; i < 2; ++i) {
            if (!ends[i].get().is_unset()) sock(ends[i].get())->fd = -1;
            ::close(fds[i]);
        }
        throw;
    }
}
Ref duplicate(Obj, Args a) {
    onearg(a, "_socket.dup");
    int fd = fcntl(descriptor(a.pos(0)), F_DUPFD_CLOEXEC, 0);
    if (fd < 0) os_error(errno);
    return int_from_i64(fd);
}
void close_fd(int fd) {
    if (::close(fd) < 0 && errno != ECONNRESET) os_error(errno);   // never retry close
}
Ref module_close(Obj, Args a) {
    onearg(a, "_socket.close");
    close_fd(descriptor(a.pos(0)));
    return none_ref();
}
Ref socket_close(Obj self, Args a) {
    noargs(a, "socket.close");
    int fd = std::exchange(sock(self)->fd, -1);
    if (fd != -1) close_fd(fd);
    return none_ref();
}
Ref detach(Obj self, Args a) {
    noargs(a, "socket.detach");
    return int_from_i64(std::exchange(sock(self)->fd, -1));
}
Ref fileno(Obj self, Args a) {
    noargs(a, "socket.fileno");
    return int_from_i64(sock(self)->fd);
}
Ref socket_repr(Obj self, Args a) {
    dunder_args(self, a, "__repr__", 0);
    auto* s = sock(self);
    return str_new("<socket object, fd=" + std::to_string(s->fd) + ", family=" + std::to_string(s->family) +
                   ", type=" + std::to_string(s->type) + ", proto=" + std::to_string(s->proto) + ">");
}
Ref finalize(Obj self, Args a) {
    dunder_args(self, a, "__del__", 0);
    auto* s = sock(self);
    if (s->fd != -1) {
        Ref pending;  // sock_finalize restores the saved exception only after close.
        try {
            // %R releases the temporary repr while formatting the warning.
            Ref text = str_new("unclosed " + name_arg(repr_of(self).get())->text);
            Obj args[] = {text.get(), self};
            i_resource_warning(Obj{}, Args{args, 2});
        } catch (PyError& e) {
            if (is_subclass(type_of(e.exc.get()), exception_class("Warning")))
                report_unraisable("Exception ignored while finalizing socket ", self, take_raised(e));
            else pending = e.exc;
        }
        ::close(std::exchange(s->fd, -1));
    }
    return none_ref();
}

// getsockaddrlen, for the families enabled in the pinned Linux build.
socklen_t address_length(int family) {
    switch (family) {
        case AF_UNIX: return sizeof(sockaddr_un);
        case AF_NETLINK: return sizeof(sockaddr_nl);
        case AF_VSOCK: return sizeof(sockaddr_vm);
        case AF_RDS:
        case AF_INET: return sizeof(sockaddr_in);
        case AF_INET6: return sizeof(sockaddr_in6);
        case AF_PACKET: return sizeof(sockaddr_ll);
        case AF_TIPC: return sizeof(sockaddr_tipc);
        case AF_CAN: return sizeof(sockaddr_can);
        case AF_ALG: return sizeof(sockaddr_alg);
        default: raise_new("OSError", "getsockaddrlen: bad family");
    }
}

// Module state keeps the exception classes even if a program rebinds their names.
Ref& resolver_error(bool host) {
    static Ref herror_type, gaierror_type;
    return host ? herror_type : gaierror_type;
}

Ref fs_string(const char* data) {
    static const std::string escape = "surrogateescape";
    return unicode_decode(data, nullptr, &escape);
}

[[noreturn]] void lookup_error(int code, bool host = false) {
    if (!host && code == EAI_SYSTEM) os_error(errno);
    Ref number = int_from_i64(code), message = decode_locale(host ? ::hstrerror(code) : ::gai_strerror(code), true);   // decode_error_message
    Ref exc = invoke(resolver_error(host).get(), {number.get(), message.get()});
    raise(exc.get());
}

using Addresses = std::unique_ptr<addrinfo, decltype(&::freeaddrinfo)>;
Addresses resolve(const char* host, const char* port, const addrinfo& hints) {
    addrinfo* result;
    int error = ::getaddrinfo(host, port, &hints, &result);
    if (error) lookup_error(error);
    return Addresses(result, ::freeaddrinfo);
}

Ref ip_text(int family, const void* packed) {
    char text[INET6_ADDRSTRLEN];
    if (!::inet_ntop(family, packed, text, sizeof(text))) os_error(errno);
    return str_new(text);
}

// setipaddr. The wildcard asks for a single passive datagram address.
// A scoped literal needs the resolver even if its address is numeric.
union InternetAddress {
    sockaddr_in v4;
    sockaddr_in6 v6;
};
int set_ip_address(const char* name, int family, InternetAddress& out) {
    if (!*name) {
        addrinfo hints{};
        hints.ai_family = family;
        hints.ai_socktype = SOCK_DGRAM;
        hints.ai_flags = AI_PASSIVE;
        auto result = resolve(nullptr, "0", hints);
        if (result->ai_family != AF_INET && result->ai_family != AF_INET6)
            raise_new("OSError", "unsupported address family");
        if (result->ai_next) raise_new("OSError", "wildcard resolved to multiple address");
        std::memcpy(&out, result->ai_addr, std::min<std::size_t>(result->ai_addrlen, sizeof(out)));
        return result->ai_family;
    }
    if (!std::strcmp(name, "255.255.255.255") || !std::strcmp(name, "<broadcast>")) {
        if (family != AF_INET && family != AF_UNSPEC) raise_new("OSError", "address family mismatched");
        out.v4 = {};
        out.v4.sin_family = AF_INET;
        out.v4.sin_addr.s_addr = INADDR_BROADCAST;
        return AF_INET;
    }
    if (family == AF_UNSPEC || family == AF_INET) {
        out.v4 = {};
        if (::inet_pton(AF_INET, name, &out.v4.sin_addr) > 0) {
            out.v4.sin_family = AF_INET;
            return AF_INET;
        }
    }
    if ((family == AF_UNSPEC || family == AF_INET6) && !std::strchr(name, '%')) {
        out.v6 = {};
        if (::inet_pton(AF_INET6, name, &out.v6.sin6_addr) > 0) {
            out.v6.sin6_family = AF_INET6;
            return AF_INET6;
        }
    }
    addrinfo hints{};
    hints.ai_family = family;
    auto result = resolve(name, nullptr, hints);
    std::memcpy(&out, result->ai_addr, std::min<std::size_t>(result->ai_addrlen, sizeof(out)));
    if (result->ai_family != AF_INET && result->ai_family != AF_INET6)
        raise_new("OSError", "unknown address family");
    return result->ai_family;
}

// makesockaddr, shared by getaddrinfo and the descriptor queries.
Ref internet_tuple(const sockaddr* address) {
    if (address->sa_family == AF_INET) {
        auto* v4 = reinterpret_cast<const sockaddr_in*>(address);
        Ref host = ip_text(AF_INET, &v4->sin_addr);
        return tuple_new({host.get(), Obj::small(ntohs(v4->sin_port))});
    }
    if (address->sa_family == AF_INET6) {
        auto* v6 = reinterpret_cast<const sockaddr_in6*>(address);
        Ref host = ip_text(AF_INET6, &v6->sin6_addr);
        return tuple_new({host.get(), Obj::small(ntohs(v6->sin6_port)),
                          Obj::small(ntohl(v6->sin6_flowinfo)), Obj::small(v6->sin6_scope_id)});
    }
    throw NotImplemented("_socket.makesockaddr for family " + std::to_string(address->sa_family));
}

// A zero address length (e.g. recvfrom from an unbound Unix sender)
// differs from an unnamed Unix address, which still has a family.
Ref make_address(const sockaddr* address, socklen_t len) {
    if (!len) return none_ref();
    if (address->sa_family != AF_UNIX) return internet_tuple(address);
    auto* path = reinterpret_cast<const sockaddr_un*>(address)->sun_path;
    constexpr auto offset = offsetof(sockaddr_un, sun_path);
    if (len > offset && !path[0]) return bytes_new({path, len - offset});
    return fs_string(path);
}

// Lib/socket.py's repr asks both, including for an unnamed Unix pair.
template<bool Peer>
Ref socket_name(Obj self, Args a) {
    const char* name = Peer ? "socket.getpeername" : "socket.getsockname";
    noargs(a, name);
    sockaddr_storage addr{};
    socklen_t len = address_length(sock(self)->family);
    if ((Peer ? ::getpeername : ::getsockname)(sock(self)->fd, reinterpret_cast<sockaddr*>(&addr), &len) < 0)
        os_error(errno);
    return make_address(reinterpret_cast<sockaddr*>(&addr), len);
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
[[noreturn]] void timed_out() { raise_new("TimeoutError", "timed out"); }

// Only connect_ex passes an errno pointer to sock_call_ex. When poll itself
// fails, internal_connect returns that errno with the OSError still set.
// _Py_CheckFunctionResult raises a SystemError from the pending exception.
[[noreturn]] void connect_ex_poll_error(int code) {
    try {
        os_error(code);
    } catch (const PyError& e) {
        Ref text = str_new("<method 'connect_ex' of '_socket.socket' objects> returned a result with an exception set");
        Ref exc = invoke(Obj::of(exception_class("SystemError")), {text.get()});
        Handling pending(e.exc);
        raise_type(exc.get(), e.exc.get(), true);
    }
}

// sock_call_ex. The wait and the syscall have different EINTR
// loops. After a false readiness indication go back to poll on the original deadline.
ssize_t sock_call(Socket* s, bool writing, Time timeout, FunctionRef<ssize_t(int)> operation,
                  bool connecting = false, int* error = nullptr) {
    Time end = 0;
    for (;;) {
        if (timeout > 0 || connecting) {
            Time left = timeout;
            if (timeout > 0) {
                if (end) left = end - monotonic();
                else end = deadline_after(timeout);
            }
            int ready = 1;
            if (timeout > 0 && left < 0) ready = 0;
            else if (s->fd != -1) {
                constexpr Time ms = 1000000;
                Time wait = left < 0 ? -1 : left / ms + (left % ms != 0);
                pollfd fd{s->fd, static_cast<short>(writing ? POLLOUT : POLLIN), 0};
                if (connecting) fd.events |= POLLERR;
                ready = ::poll(&fd, 1, static_cast<int>(std::min<Time>(wait, INT_MAX)));
                if (ready < 0) {
                    if (errno != EINTR) {
                        if (error) connect_ex_poll_error(errno);
                        os_error(errno);
                    }
                    check_signals();
                    continue;
                }
            }
            if (!ready) {
                if (!error) timed_out();
                *error = EWOULDBLOCK;
                return -1;
            }
        }
        for (;;) {
            ssize_t n = operation(s->fd);
            if (n >= 0) {
                if (error) *error = 0;
                return n;
            }
            if (errno != EINTR) break;
            check_signals();
        }
        if (s->timeout > 0 && (errno == EWOULDBLOCK || errno == EAGAIN)) continue;
        if (!error) os_error(errno);
        *error = errno;
        return -1;
    }
}

// Pin the actual bytes across the wait, including conversion of later arguments
// and every signal callback. The memoryview itself also holds its exporter.
struct Buffer {
    Ref exporter;
    char* data = nullptr;
    std::int64_t length = 0;
    Buffer(const Buffer&) = delete;
    Buffer& operator=(const Buffer&) = delete;
    Buffer(Obj v, const char* writable = nullptr) {
        // slot_bf_getbuffer can fail in user code before a view exists.
        // w* clears that exception, y* and PyBUF_SIMPLE propagate it.
        if (!is_memoryview(v) && (!is_bytes_like(v) || (is_subclass_instance(v) && overrides_builtin(v, "__buffer__"))) &&
            !type_lookup(type_of(v), BELLA_NAME("__buffer__")).is_unset()) {
            try {
                Ref result = call_special(v, "__buffer__", {Obj::small(writable ? 1 : 0)});
                if (!is_memoryview(result.get()))
                    raise_new("TypeError", type_of(v)->name + ".__buffer__() must return a memoryview, not " +
                                           type_of(result.get())->name);
                throw NotImplemented("[P2+] the buffer protocol (__buffer__)");
            } catch (const PyError& e) {
                if (!writable) rethrow(e);
            }
            readonly(v, writable);
        }
        if (is_kind(v, Kind::ByteArray) || (!writable && is_kind(v, Kind::Bytes))) {
            data = bytes_data(v).data();
            length = static_cast<std::int64_t>(bytes_data(v).size());
        } else if (is_memoryview(v)) {
            if (!writable) {
                auto view = simple_view(v);
                data = const_cast<char*>(view.data());
                length = static_cast<std::int64_t>(view.size());
            } else {
                Ref target = i_view_target(Obj{}, Args{&v, 1});
                if (target.get() == None()) readonly(v, writable);
                auto& parts = static_cast<Tuple*>(target.get().object())->items;
                length = index_value(parts[2]);
                if (length) data = bytes_data(parts[0]).data() + index_value(parts[1]);
            }
        } else {
            if (writable) readonly(v, writable);
            raise_new("TypeError", "a bytes-like object is required, not '" + name_cut(type_of(v)->name, 100) + "'");
        }
        Obj args[] = {v, Obj::small(1)};
        i_buffer_export(Obj{}, Args{args, 2});
        exporter = Ref::share(v);
    }
    [[noreturn]] static void readonly(Obj v, const std::string& name) {
        raise_new("TypeError", parsed_argument_message(name + "() argument 1 must be read-write bytes-like object, not ", v));
    }
    ~Buffer() {
        Obj args[] = {exporter.get(), Obj::small(-1)};
        try {
            i_buffer_export(Obj{}, Args{args, 2});
        } catch (...) {
        }
    }
};

// Allocation failure is observable before address conversion and even
// before a deferred recvmsg. Inlining lets GCC elide that unused allocation.
[[gnu::noinline]]
std::unique_ptr<char[]> receive_storage(std::int64_t size) {
    // PyBytesWriter_Create -> _PyBytes_FromSize. _PyBytesObject_SIZE is
    // offsetof(PyBytesObject, ob_sval) + 1 (bytes.__basicsize__ on the pin).
    if (size > SSIZE_MAX - 33) raise_new("OverflowError", "byte string is too large");
    return std::make_unique_for_overwrite<char[]>(size);
}
[[noreturn]] void deferred(const std::string& name) {
    throw NotImplemented("_socket." + name + " (sockets: step 3 or later)");
}
void require_family(int family, const char* name) {
    if (family != AF_INET && family != AF_INET6 && family != AF_UNIX) deferred(name);
}

// sock_recv_guts and sock_recvfrom_guts. Only recv and recv_into
// return immediately for a zero length. recvfrom consumes a datagram.
ssize_t receive(Socket* s, char* buf, std::int64_t size, int flags, const char* name, Ref* sender) {
    socklen_t len = 0;
    if (sender) {
        len = address_length(s->family);
        require_family(s->family, name);
    } else if (!size) return 0;
    sockaddr_storage storage;
    auto* address = reinterpret_cast<sockaddr*>(&storage);
    auto n = sock_call(s, false, s->timeout, [&](int fd) {
        if (!sender) return ::recv(fd, buf, size, flags);
        storage = {};
        return ::recvfrom(fd, buf, size, flags, address, &len);
    });
    if (sender) *sender = make_address(address, len);
    return n;
}

Ref socket_recv_impl(Obj self, Args a, bool from) {
    const char* name = from ? "recvfrom" : "recv";
    tuple_args(a, name, 1, 2);
    auto size = ssize_arg(a.pos(0));
    int flags = a.npos == 2 ? format_i(a.pos(1)) : 0;
    if (size < 0) raise_new("ValueError", std::string("negative buffersize in ") + name);
    auto data = receive_storage(size);
    Ref sender;
    auto n = receive(sock(self), data.get(), size, flags, name, from ? &sender : nullptr);
    // MSG_TRUNC can report the whole datagram. PyBytesWriter_FinishWithSize
    // refuses a size larger than the allocation, unlike the into methods.
    if (n > size) raise_new("ValueError", "size larger than allocated size");
    Ref bytes = bytes_new(std::string_view(data.get(), n));
    if (from) return tuple_new({bytes.get(), sender.get()});
    return bytes;
}
template<bool From>
Ref socket_recv(Obj self, Args a) {
    return socket_recv_impl(self, a, From);
}

// PyArg_ParseTupleAndKeywords (Python/getargs.c, vgetargskeywords_impl).
// Unlike Clinic, convert each slot as it is found, before checking leftovers.
// The only '$' in socketmodule.c follows an unconverted O (sendmsg_afalg).
void parse_keywords(Args a, const std::string& name, std::initializer_list<const char*> names,
                    std::size_t required, std::size_t positional, FunctionRef<void(std::size_t, Obj)> convert) {
    if (a.npos + a.nkw > names.size())
        raise_new("TypeError", name + "() takes at most " + std::to_string(names.size()) +
                               (a.npos ? " arguments (" : " keyword arguments (") +
                               std::to_string(a.npos + a.nkw) + " given)");
    if (a.npos > positional)
        raise_new("TypeError", name + "() takes at most 1 positional argument (" + std::to_string(a.npos) + " given)");
    Ref kw;
    if (a.nkw) {
        kw = dict_new();
        for (std::size_t i = 0; i < a.nkw; ++i)
            dict_set(static_cast<Dict*>(kw.get().object()), Obj::of(a.kwnames[i]), a.kw(i));
    }
    auto lookup = [&](const char* key) { return dict_get(static_cast<Dict*>(kw.get().object()), Obj::of(intern(key))); };
    std::size_t left = a.nkw;
    for (std::size_t i = 0; i < names.size(); ++i) {
        const char* key = names.begin()[i];
        Obj value;
        if (i < a.npos) value = a.pos(i);
        else if (left) {
            value = lookup(key);
            if (!value.is_unset()) --left;
        }
        if (!value.is_unset()) convert(i, value);
        else if (i < required)
            raise_new("TypeError", name + "() missing required argument '" + key + "' (pos " + std::to_string(i + 1) + ")");
        else if (!left) break;
    }
    if (!left) return;
    for (std::size_t i = 0; i < a.npos; ++i) {
        const char* key = names.begin()[i];
        if (!lookup(key).is_unset())
            raise_new("TypeError", "argument for " + name + "() given by name ('" + key + "') and position (" +
                                   std::to_string(i + 1) + ")");
    }
    for (std::size_t i = 0; i < a.nkw; ++i)
        if (std::find(names.begin(), names.end(), a.kwnames[i]->text) == names.end())
            unexpected_keyword(name + "()", a.kwnames[i], names);
    raise_new("TypeError", "invalid keyword argument for " + name + "()");
}

Ref socket_recv_into_impl(Obj self, Args a, bool from) {
    const char* name = from ? "recvfrom_into" : "recv_into";
    std::optional<Buffer> buf;
    std::int64_t size = 0;
    int flags = 0;
    parse_keywords(a, name, {"buffer", "nbytes", "flags"}, 1, 3, [&](std::size_t i, Obj v) {
        if (i == 0) buf.emplace(v, name);
        else if (i == 1) size = ssize_arg(v);
        else flags = format_i(v);
    });
    if (size < 0) {
        buf.reset();
        raise_new("ValueError", std::string("negative buffersize in ") + name);
    }
    if (size == 0) size = buf->length;
    if (size > buf->length) {
        buf.reset();
        raise_new("ValueError", from ? "nbytes is greater than the length of the buffer" : "buffer too small for requested bytes");
    }
    Ref sender;
    auto n = receive(sock(self), buf->data, size, flags, name, from ? &sender : nullptr);
    buf.reset();
    Ref count = int_from_i64(n);
    if (from) return tuple_new({count.get(), sender.get()});
    return count;
}
template<bool From>
Ref socket_recv_into(Obj self, Args a) {
    return socket_recv_into_impl(self, a, From);
}

template<bool All>
Ref socket_send(Obj self, Args a) {
    clinic(a, All ? "sendall" : "send", All ? "socket.sendall" : "socket.send", 1, 2);
    Buffer buf(a.pos(0));
    int flags = a.npos == 2 ? c_int_arg(a.pos(1)) : 0;
    Socket* s = sock(self);
    Time timeout = s->timeout;
    Time end = All && timeout > 0 ? deadline_after(timeout) : 0;
    do {
        auto n = sock_call(s, true, timeout, [&](int fd) { return ::send(fd, buf.data, buf.length, flags); });
        if (!All) return int_from_i64(n);
        if (n) buf.data += n;
        buf.length -= n;
        check_signals();                         // send may succeed partially on interruption
        if (end && buf.length) {
            timeout = end - monotonic();
            if (timeout <= 0) timed_out();
        }
    } while (buf.length);
    return none_ref();
}
Ref socket_shutdown(Obj self, Args a) {
    onearg(a, "socket.shutdown");
    int how = c_int_arg(a.pos(0));
    // sock_shutdown is a single direct call, with neither a readiness wait nor a retry.
    if (::shutdown(sock(self)->fd, how) < 0) os_error(errno);
    return none_ref();
}

using Entry = std::pair<const char*, NativeFn>;

// Install even the later steps' descriptors. Parse arguments up to the
// deferred operation, including calls to the program's conversion methods.
const char* string_data(Obj v) {
    if (utf8_with_errors(v, "strict").find('\0') != std::string::npos)
        raise_new("ValueError", "embedded null character");
    return as_str(v)->text.c_str();
}
const char* string_arg(Obj v, const std::string& where) {
    if (!as_str(v)) raise_new("TypeError", parsed_argument_message(where + " must be str, not ", v));
    return string_data(v);
}

unsigned unsigned_arg(Obj v, std::int64_t limit, const std::string& type) {
    Ref i = int_index_of(v);
    if (int_is_negative(i.get())) raise_new("ValueError", "Cannot convert negative int");
    std::int64_t value;
    if (!int_fits_i64(i.get(), value) || value > limit)
        raise_new("OverflowError", "Python int too large for C " + type);
    return static_cast<unsigned>(value);
}

// getargs.c B, H, I, k and K: accept signed and unsigned values, warn
// outside the combined range, then use the low bits.
template<unsigned Bits>
std::uint64_t bitfield_arg(Obj v) {
    Ref index = int_index_of(v);
    bool negative;
    std::vector<std::uint64_t> words;
    int_words(index.get(), negative, words);
    auto low = words.empty() ? 0 : words[0];
    constexpr auto mask = UINT64_MAX >> (64 - Bits);
    if (words.size() > 1 || low > (negative ? UINT64_C(1) << (Bits - 1) : mask))
        warn_ex("DeprecationWarning", "integer value out of range");
    return (negative ? -low : low) & mask;
}

// Lib/encodings/idna.py Codec.encode, ASCII path. Empty labels (except
// the last) win even over an earlier long label. The exception holds the
// original object. A str subclass can override truth, encode and len.
[[noreturn]] void label_error(Obj host, std::size_t offset, std::size_t length) {
    Ref exc = invoke(Obj::of(exception_class("UnicodeEncodeError")),
                     {Obj::of(BELLA_NAME("idna")), host, Obj::small(offset),
                      Obj::small(offset + (length ? length : 1)),
                      str_new(length ? "label too long" : "label empty").get()});
    raise(exc.get());
}

void check_labels(Obj host, std::string_view text) {
    std::size_t first_long = std::string_view::npos, length = 0;
    for (std::size_t start = 0; start < text.size();) {
        auto end = text.find('.', start);
        if (end == start) label_error(host, start, 0);
        if (end == std::string_view::npos) end = text.size();
        if (end - start >= 64 && first_long == std::string_view::npos) {
            first_long = start;
            length = end - start;
        }
        start = end + 1;
    }
    if (length) label_error(host, first_long, length);
}

std::string idna_ascii(Obj host) {
    auto* text = as_str(host);
    if (!text->ascii)
        throw NotImplemented("the idna codec for a host name with a character outside ASCII");
    Ref encoded;
    try {
        if (type_of(host) == types().str) {
            check_labels(host, text->text);
            return text->text;
        }
        if (!truth(host)) return {};
        // A UnicodeEncodeError switches to the codec's second path. A non-exact
        // result can supply its own split, labels and finalizer.
        constexpr auto custom = "the idna codec for a host name whose encode is the program's own";
        try {
            encoded = invoke(getattr(host, BELLA_NAME("encode")).get(), {Obj::of(BELLA_NAME("ascii"))});
        } catch (const PyError& e) {
            if (is_subclass(type_of(e.exc.get()), exception_class("UnicodeEncodeError"))) throw NotImplemented(custom);
            rethrow(e);
        }
        auto* result = type_of(encoded.get());
        if (result != types().bytes && result != types().bytearray) throw NotImplemented(custom);
        check_labels(host, bytes_data(encoded.get()));
        object_size(host);
    } catch (const PyError& e) {
        add_note(e.exc.get(), "encoding with 'idna' codec failed");
        rethrow(e);
    }
    if (is_kind(encoded.get(), Kind::ByteArray))
        warn_ex("RuntimeWarning", "encoder idna returned bytearray instead of bytes; use codecs.encode() to encode to arbitrary types");
    return bytes_data(encoded.get());
}

// getargs.c 'et' copies the encoded result and rejects embedded NULs.
std::string host_arg(Args a, const std::string& name) {
    tuple_args(a, name, 1, 1);
    Obj v = a.pos(0);
    if (!as_str(v) && !is_bytes_like(v))
        raise_new("TypeError", parsed_argument_message(name + "() argument 1 must be str, bytes or bytearray, not ", v));
    auto text = as_str(v) ? idna_ascii(v) : bytes_data(v);
    if (text.find('\0') != std::string::npos)
        raise_new("TypeError", parsed_argument_message(name + "() argument 1 must be encoded string without null bytes, not ", v));
    return text;
}

// idna_converter borrows octets and compact ASCII directly. In particular
// a bytearray is not pinned while the port's __index__ runs.
const std::string& address_host(Obj host, std::string& encoded) {
    if (is_bytes_like(host)) return bytes_data(host);
    auto* text = as_str(host);
    if (!text) raise_new("TypeError", "str, bytes or bytearray expected, not " + type_of(host)->name);
    if (text->ascii && type_of(host) == types().str) return text->text;
    try {
        encoded = idna_ascii(host);
    } catch (const PyError&) {
        raise_new("TypeError", "encoding of hostname failed");
    }
    return encoded;
}

Ref socket_setsockopt(Obj self, Args a) {
    tuple_args(a, "setsockopt", 3, 4);
    int level = format_i(a.pos(0));
    int key = format_i(a.pos(1));
    Obj value = a.pos(2);
    socklen_t len = a.npos == 4 ? bitfield_arg<32>(a.pos(3)) : 0;
    if (a.npos == 3 && value == None())
        raise_new("TypeError", "setsockopt() requires 4 arguments when the third argument is None");
    if (a.npos == 4 && value != None())
        raise_new("TypeError", "setsockopt() only takes 4 arguments when the third argument is None (got " + fully_qualified_name(type_of(value)) + ")");
    auto* s = sock(self);
    if (s->family == AF_VSOCK) {
        bitfield_arg<64>(value);
        deferred("setsockopt");
    }
    int flag;
    const void* data = nullptr;
    std::optional<Buffer> buf;
    if (is_int(value) || !type_lookup(type_of(value), BELLA_NAME("__index__")).is_unset()) {
        flag = format_i(value);
        data = &flag;
        len = sizeof(flag);
    } else if (value != None()) {
        if (!is_bytes_like(value) && !is_memoryview(value) && type_lookup(type_of(value), BELLA_NAME("__buffer__")).is_unset())
            raise_new("TypeError", "socket option should be int, bytes-like object or None (got " + fully_qualified_name(type_of(value)) + ")");
        buf.emplace(value);
        data = buf->data;
        len = static_cast<socklen_t>(buf->length);
    }
    require_family(s->family, "setsockopt");
    int result = ::setsockopt(s->fd, level, key, data, len);
    buf.reset();
    if (result < 0) os_error(errno);
    return none_ref();
}

Ref socket_getsockopt(Obj self, Args a) {
    tuple_args(a, "getsockopt", 2, 3);
    int level = format_i(a.pos(0));
    int key = format_i(a.pos(1));
    int size = a.npos == 3 ? format_i(a.pos(2)) : 0;
    auto* s = sock(self);
    if (size && s->family == AF_VSOCK)
        raise_new("OSError", "getsockopt string buffer not allowed");
    if (size < 0 || size > 1024) raise_new("OSError", "getsockopt buflen out of range");
    require_family(s->family, "getsockopt");
    if (!size) return int_from_i64(option(s->fd, key, level));
    char data[1024];
    socklen_t len = size;
    if (::getsockopt(s->fd, level, key, data, &len) < 0) os_error(errno);
    return bytes_new({data, len});
}

Args tuple_fields(Obj v) {
    const auto& items = static_cast<Tuple*>(v.object())->items;
    return Args{items.data(), items.size()};
}

struct SocketAddress {
    union {
        InternetAddress ip{};
        sockaddr_un un;
    };
    socklen_t length;
    const sockaddr* data() const { return reinterpret_cast<const sockaddr*>(this); }
};

// Bind, connect, sendto and sendmsg consume the resulting address. Deferred operations must
// finish this same conversion before they can stop.
void address_arg(Socket* s, Obj value, const std::string& caller, SocketAddress* output = nullptr) {
    int family = s->family, proto = s->proto;
    if (family == AF_UNIX) {
        Ref path = as_str(value) ? fs_encode(value) : Ref::share(value);
        Buffer buf(path.get());
        bool abstract = !buf.length || !buf.data[0];
        auto size = static_cast<std::size_t>(buf.length) + !abstract;
        if (size > sizeof(sockaddr_un::sun_path)) raise_new("OSError", "AF_UNIX path too long");
        if (output) {
            output->un = {};
            output->un.sun_family = s->family;
            if (buf.length) std::memcpy(output->un.sun_path, buf.data, buf.length);
            output->length = offsetof(sockaddr_un, sun_path) + size;
        }
        return;
    }
    auto fields = [&](const char* af, std::size_t lo, std::size_t hi, const char* message) {
        if (!is_kind(value, Kind::Tuple)) {
            if (!af) raise_new("SystemError", "new style getargs format but argument is not a tuple");
            auto where = family == AF_VSOCK ? std::string("getsockaddrarg: ") : caller + "(): ";
            raise_new("TypeError", where + af + " address must be tuple, not " + name_cut(type_of(value)->name, 500));
        }
        Args a = tuple_fields(value);
        if (message && (a.npos < lo || a.npos > hi)) raise_new("TypeError", message);
        tuple_args(a, family == AF_VSOCK ? "getsockaddrarg" : "function", lo, hi);
        return a;
    };
    switch (family) {
        case AF_NETLINK:
        case AF_VSOCK: {
            auto a = family == AF_NETLINK
                ? fields("AF_NETLINK", 2, 2, "AF_NETLINK address must be a pair (pid, groups)")
                : fields("AF_VSOCK", 2, 2, nullptr);
            bitfield_arg<32>(a.pos(0));
            bitfield_arg<32>(a.pos(1));
            return;
        }
        case AF_RDS:
        case AF_INET:
        case AF_INET6: {
            bool v6 = family == AF_INET6;
            auto a = v6 ? fields("AF_INET6", 2, 4, "AF_INET6 address must be a tuple (host, port[, flowinfo[, scopeid]])")
                        : fields("AF_INET", 2, 2, "AF_INET address must be a pair (host, port)");
            std::string encoded;
            const auto& name = address_host(a.pos(0), encoded);
            if (name.find('\0') != std::string::npos)
                raise_new("TypeError", "host name must not contain null character");
            int port;
            std::uint32_t flow = 0, scope = 0;
            try {
                port = format_i(a.pos(1));
                if (a.npos > 2) flow = bitfield_arg<32>(a.pos(2));
                if (a.npos > 3) scope = bitfield_arg<32>(a.pos(3));
            } catch (const PyError& e) {
                if (!is_subclass(type_of(e.exc.get()), exception_class("OverflowError"))) rethrow(e);
                raise_new("OverflowError", caller + "(): port must be 0-65535.");
            }
            InternetAddress local{};
            auto& address = output ? output->ip : local;
            if (output) output->length = address_length(family);
            set_ip_address(name.c_str(), v6 ? AF_INET6 : AF_INET, address);
            if (port < 0 || port > 65535) raise_new("OverflowError", caller + "(): port must be 0-65535.");
            if (flow > 0xfffff) raise_new("OverflowError", caller + "(): flowinfo must be 0-1048575.");
            if (v6) {
                address.v6.sin6_family = s->family;
                address.v6.sin6_port = htons(port);
                address.v6.sin6_flowinfo = htonl(flow);
                address.v6.sin6_scope_id = scope;
            } else {
                address.v4.sin_family = AF_INET;
                address.v4.sin_port = htons(port);
            }
            return;
        }
        case AF_PACKET: {
            auto a = fields("AF_PACKET", 2, 5, "AF_PACKET address must be a tuple of two to five elements");
            try {
                string_arg(a.pos(0), "AF_PACKET interface");
                for (std::size_t i = 1; i < std::min<std::size_t>(a.npos, 4); ++i) format_i(a.pos(i));
                if (a.npos == 5) { Buffer hardware(a.pos(4)); }
            } catch (const PyError& e) {
                if (!is_subclass(type_of(e.exc.get()), exception_class("OverflowError"))) rethrow(e);
                raise_new("OverflowError", caller + "(): address argument out of range");
            }
            deferred(caller);  // SIOCGIFINDEX precedes the hardware length and protocol checks.
        }
        case AF_TIPC: {
            auto a = fields("AF_TIPC", 4, 5, "AF_TIPC address must be a tuple (addr_type, v1, v2, v3[, scope])");
            auto type = bitfield_arg<32>(a.pos(0));
            for (std::size_t i = 1; i < a.npos; ++i) bitfield_arg<32>(a.pos(i));
            if (type != TIPC_ADDR_NAMESEQ && type != TIPC_ADDR_NAME && type != TIPC_ADDR_ID)
                raise_new("TypeError", "Invalid address type");
            return;
        }
        case AF_CAN: {
            if (proto != CAN_RAW && proto != CAN_BCM && proto != CAN_ISOTP && proto != CAN_J1939)
                raise_new("OSError", caller + "(): unsupported CAN protocol");
            auto a = proto == CAN_ISOTP ? fields(nullptr, 3, 3, nullptr)
                   : proto == CAN_J1939 ? fields(nullptr, 4, 4, nullptr)
                   : fields("AF_CAN", 1, 1, "AF_CAN address must be a tuple (interface, )");
            Ref interface = fs_converter(a.pos(0));
            if (proto == CAN_ISOTP) {
                bitfield_arg<64>(a.pos(1));
                bitfield_arg<64>(a.pos(2));
            } else if (proto == CAN_J1939) {
                bitfield_arg<64>(a.pos(1));
                bitfield_arg<32>(a.pos(2));
                bitfield_arg<8>(a.pos(3));
            }
            auto size = bytes_data(interface.get()).size();
            if (size >= IFNAMSIZ) raise_new("OSError", "AF_CAN interface name too long");
            if (size) deferred(caller);  // SIOCGIFINDEX
            return;
        }
        case AF_ALG: {
            auto a = fields("AF_ALG", 2, 4, "AF_ALG address must be a tuple (type, name[, feat[, mask]])");
            string_arg(a.pos(0), "AF_ALG type");
            string_arg(a.pos(1), "AF_ALG name");
            for (std::size_t i = 2; i < a.npos; ++i) bitfield_arg<16>(a.pos(i));
            if (as_str(a.pos(0))->text.size() >= sizeof(sockaddr_alg::salg_type))
                raise_new("ValueError", "AF_ALG type too long.");
            if (as_str(a.pos(1))->text.size() >= sizeof(sockaddr_alg::salg_name))
                raise_new("ValueError", "AF_ALG name too long.");
            return;
        }
        default: raise_new("OSError", caller + "(): bad family");
    }
}

SocketAddress destination(Socket* s, Obj value, const char* name) {
    int family = s->family;
    SocketAddress address{};
    address_arg(s, value, name, &address);
    require_family(family, name);
    return address;
}

Ref socket_bind(Obj self, Args a) {
    onearg(a, "socket.bind");
    auto* s = sock(self);
    auto address = destination(s, a.pos(0), "bind");
    if (::bind(s->fd, address.data(), address.length) < 0) os_error(errno);
    return none_ref();
}

// sock_connect_impl: after writability, SO_ERROR distinguishes success from failure.
int connect_status(int fd) {
    int error;
    socklen_t len = sizeof(error);
    if (::getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &len) < 0) return -1;
    if (!error || error == EISCONN) return 0;
    errno = error;
    return -1;
}

template<bool Ex>
Ref socket_connect(Obj self, Args a) {
    onearg(a, Ex ? "socket.connect_ex" : "socket.connect");
    const char* name = Ex ? "connect_ex" : "connect";
    auto* s = sock(self);
    auto address = destination(s, a.pos(0), name);
    int error = 0;
    if (::connect(s->fd, address.data(), address.length) < 0) {
        error = errno;
        // An interrupted blocking connect continues asynchronously. Do not
        // repeat connect. The handler may raise or change the socket's mode.
        if (error == EINTR) check_signals();
        bool wait = error == EINTR ? s->timeout != 0 : s->timeout > 0 && error == EINPROGRESS;
        if (wait) sock_call(s, true, s->timeout, [](int fd) { return connect_status(fd); }, true, Ex ? &error : nullptr);
        else if (!Ex) os_error(error);
    }
    return Ex ? int_from_i64(error) : none_ref();
}

Ref socket_listen(Obj self, Args a) {
    tuple_args(a, "listen", 0, 1);
    int backlog = a.npos ? format_i(a.pos(0)) : std::min(SOMAXCONN, 128);
    auto* s = sock(self);
    require_family(s->family, "listen");
    if (::listen(s->fd, std::max(backlog, 0)) < 0) os_error(errno);
    return none_ref();
}

Ref socket_accept(Obj self, Args a) {
    noargs(a, "socket._accept");
    auto* s = sock(self);
    socklen_t len = address_length(s->family);
    require_family(s->family, "_accept");
    sockaddr_storage storage{};
    auto* address = reinterpret_cast<sockaddr*>(&storage);
    static int accept4_works = -1;
    int accepted = sock_call(s, false, s->timeout, [&](int fd) {
        if (accept4_works) {
            int result = ::accept4(fd, address, &len, SOCK_CLOEXEC);
            if (result < 0 && accept4_works == -1) accept4_works = errno != ENOSYS;
            if (accept4_works) return result;
        }
        return ::accept(fd, address, &len);
    });
    try {
        if (!accept4_works && fcntl(accepted, F_SETFD, FD_CLOEXEC) < 0) os_error(errno);
        Ref number = int_from_i64(accepted);
        Ref remote = make_address(address, len);
        return tuple_new({number.get(), remote.get()});
    } catch (...) {
        ::close(accepted);
        throw;
    }
}

Ref socket_sendto(Obj self, Args a) {
    if (a.nkw) raise_new("TypeError", "socket.sendto() takes no keyword arguments");
    if (a.npos != 2 && a.npos != 3)
        raise_new("TypeError", "sendto() takes 2 or 3 arguments (" + std::to_string(a.npos) + " given)");
    Buffer buf(a.pos(0));
    int flags = a.npos == 3 ? format_i(a.pos(1)) : 0;
    auto* s = sock(self);
    auto address = destination(s, a.pos(a.npos - 1), "sendto");
    auto n = sock_call(s, true, s->timeout, [&](int fd) {
        return ::sendto(fd, buf.data, buf.length, flags, address.data(), address.length);
    });
    return int_from_i64(n);
}

// SOCKLEN_T_LIMIT and get_CMSG_LEN/get_CMSG_SPACE on Linux. For SPACE
// CPython reserves room for padding on both sides using CMSG_SPACE(1).
constexpr std::size_t socklen_limit = INT_MAX;
template<bool Space>
bool cmsg_size(std::size_t length, std::size_t& size) {
    if (length > socklen_limit - (Space ? CMSG_SPACE(1) : CMSG_LEN(0))) return false;
    size = Space ? CMSG_SPACE(length) : CMSG_LEN(length);
    return size <= socklen_limit && size >= length;
}
template<bool Space>
Ref socket_cmsg(Obj, Args a) {
    const char* name = Space ? "CMSG_SPACE" : "CMSG_LEN";
    tuple_args(a, name, 1, 1);
    auto length = ssize_arg(a.pos(0));
    std::size_t size;
    if (length < 0 || !cmsg_size<Space>(length, size))
        raise_new("OverflowError", std::string(name) + "() argument out of range");
    return int_from_i64(size);
}

Ref message_tuple(Obj value, const char* argument) {
    try {
        return sequence_tuple(value);
    } catch (const PyError&) {
        raise_new("TypeError", std::string(argument) + " must be an iterable");
    }
}

struct MessageBuffers {
    std::vector<std::optional<Buffer>> buffers;
    void acquire(Args items, bool writable, std::unique_ptr<iovec[]>* iov = nullptr) {
        const char* name = writable ? "recvmsg_into" : "sendmsg";
        if (items.npos > INT_MAX) raise_new("OSError", std::string(name) + "() argument 1 is too long");
        if (iov && items.npos) *iov = std::make_unique_for_overwrite<iovec[]>(items.npos);
        buffers = decltype(buffers)(items.npos);
        for (std::size_t i = 0; i < items.npos; ++i) {
            auto& buf = buffers[i].emplace(items.pos(i), writable ? name : nullptr);
            if (iov) (*iov)[i] = {buf.data, static_cast<std::size_t>(buf.length)};
        }
    }
    void send_iovec(Obj value, std::unique_ptr<iovec[]>* iov = nullptr) {
        // sock_sendmsg_iovec drops the tuple before parsing control data.
        Ref parts = message_tuple(value, "sendmsg() argument 1");
        acquire(tuple_fields(parts.get()), false, iov);
    }
    ~MessageBuffers() {
        for (auto& buf : buffers) buf.reset();  // PyBuffer_Release in acquisition order
    }
};

template<bool Into>
Ref socket_recvmsg(Obj self, Args a) {
    const char* name = Into ? "recvmsg_into" : "recvmsg";
    tuple_args(a, name, 1, 3);
    auto size = Into ? 0 : ssize_arg(a.pos(0));
    auto control = a.npos > 1 ? ssize_arg(a.pos(1)) : 0;
    if (a.npos > 2) format_i(a.pos(2));
    Ref parts;
    MessageBuffers data;
    std::unique_ptr<char[]> storage;
    if (Into) {
        parts = message_tuple(a.pos(0), "recvmsg_into() argument 1");
        data.acquire(tuple_fields(parts.get()), true);
    } else {
        if (size < 0) raise_new("ValueError", "negative buffer size in recvmsg()");
        storage = receive_storage(size);
    }
    // sock_recvmsg_guts asks for the address length before checking controllen.
    address_length(sock(self)->family);
    if (control < 0 || control > INT_MAX) raise_new("ValueError", "invalid ancillary data buffer length");
    deferred(name);
}

struct ControlItem {
    int level, type;
    std::optional<Buffer> data;
};

// Python/getargs.c converttuple for the nested (iiy*) in sendmsg.
void control_item(Obj value, ControlItem& item) {
    Ref converted;
    if (!is_kind(value, Kind::Tuple)) {
        if (!is_sequence(value) || as_str(value) || is_bytes_like(value))
            raise_new("TypeError", parsed_argument_message(
                "[sendmsg() ancillary data items]() argument must be 3-item tuple, not ", value));
        auto n = index_value(i_sequence_size(Obj{}, Args{&value, 1}).get());
        if (n != 3) raise_new("TypeError", "argument must be sequence of length 3, not " + std::to_string(n));
        converted = sequence_tuple(value);
        value = converted.get();
    }
    auto fields = tuple_fields(value);
    if (fields.npos != 3)
        raise_new("TypeError", "argument must be tuple of length 3, not " + std::to_string(fields.npos));
    item.level = format_i(fields.pos(0));
    item.type = format_i(fields.pos(1));
    item.data.emplace(fields.pos(2));
}

// _socket_socket_sendmsg_impl. Even a deferred control message must pass
// all the conversions, space checks and allocation before the call.
void send_controls(Args items) {
    struct Controls {
        std::vector<ControlItem> entries;
        ~Controls() {
            for (auto& item : entries) item.data.reset();
        }
    } controls{std::vector<ControlItem>(items.npos)};
    std::size_t total = 0;
    for (std::size_t i = 0; i < items.npos; ++i) {
        auto& item = controls.entries[i];
        control_item(items.pos(i), item);
        std::size_t space;
        if (!cmsg_size<true>(item.data->length, space)) raise_new("OSError", "ancillary data item too large");
        if (space > socklen_limit - total) raise_new("OSError", "too much ancillary data");
        total += space;
    }

    auto block = std::make_unique<unsigned char[]>(total);  // CMSG_NXTHDR needs the zero fill
    msghdr msg{};
    msg.msg_control = block.get();
    msg.msg_controllen = total;
    cmsghdr* header = nullptr;
    for (auto& item : controls.entries) {
        bool first = !header;
        header = first ? CMSG_FIRSTHDR(&msg) : CMSG_NXTHDR(&msg, header);
        if (!header)
            raise_new("RuntimeError", first ? "unexpected NULL result from CMSG_FIRSTHDR()" :
                                              "unexpected NULL result from CMSG_NXTHDR()");
        std::size_t length = item.data->length, size;
        if (!cmsg_size<false>(length, size)) raise_new("RuntimeError", "item size out of range for CMSG_LEN()");
        auto fits = [&](unsigned char* start, std::size_t need) {
            auto offset = static_cast<std::size_t>(start - block.get());
            return offset <= total && need <= total - offset;
        };
        if (!fits(reinterpret_cast<unsigned char*>(header), size) || !fits(CMSG_DATA(header), length))
            raise_new("RuntimeError", "ancillary data does not fit in calculated space");
        header->cmsg_len = size;
        header->cmsg_level = item.level;
        header->cmsg_type = item.type;
        if (length) std::memcpy(CMSG_DATA(header), item.data->data, length);
    }
    throw NotImplemented("_socket.sendmsg ancillary data");
}

Ref socket_sendmsg(Obj self, Args a) {
    clinic(a, "sendmsg", "socket.sendmsg", 1, 4);
    int flags = a.npos >= 3 ? c_int_arg(a.pos(2)) : 0;
    auto* s = sock(self);
    int family = s->family;
    SocketAddress address{};
    msghdr msg{};
    if (a.npos == 4 && a.pos(3) != None()) {
        address_arg(s, a.pos(3), "sendmsg", &address);
        msg.msg_name = &address;
        msg.msg_namelen = address.length;
    }
    MessageBuffers data;
    std::unique_ptr<iovec[]> iov;
    data.send_iovec(a.pos(0), &iov);
    msg.msg_iov = iov.get();
    msg.msg_iovlen = data.buffers.size();
    Ref controls;
    if (a.npos >= 2) {
        controls = message_tuple(a.pos(1), "sendmsg() argument 2");
        auto items = tuple_fields(controls.get());
        if (items.npos) send_controls(items);
    }
    require_family(family, "sendmsg");
    auto n = sock_call(s, true, s->timeout, [&](int fd) { return ::sendmsg(fd, &msg, flags); });
    return int_from_i64(n);
}

Ref socket_sendmsg_afalg(Obj self, Args a) {
    if (sock(self)->family != AF_ALG) raise_new("OSError", "algset is only supported for AF_ALG");
    MessageBuffers data;
    std::optional<Buffer> iv;
    Obj msg, op, assoclen;
    parse_keywords(a, "sendmsg_afalg", {"msg", "op", "iv", "assoclen", "flags"}, 0, 1,
                   [&](std::size_t i, Obj v) {
        if (i == 0) msg = v;
        else if (i == 1 || i == 3) {  // O! checks the type here, converts after parsing
            if (!is_int(v)) raise_new("TypeError", parsed_argument_message(
                "sendmsg_afalg() argument " + std::to_string(i + 1) + " must be int, not ", v));
            (i == 1 ? op : assoclen) = v;
        } else if (i == 2) iv.emplace(v);
        else if (i == 4) format_i(v);
    });
    std::int64_t n;
    if (op.is_unset() || !int_fits_i64(op, n) || n < 0 || n > INT_MAX)
        raise_new("TypeError", "Invalid or missing argument 'op'");
    if (!assoclen.is_unset() && c_int_arg(assoclen) < 0)
        raise_new("TypeError", "assoclen must be positive");
    if (!msg.is_unset()) data.send_iovec(msg);
    deferred("sendmsg_afalg");
}

Ref get_address_info(Obj, Args a) {
    Obj host, port;
    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    parse_keywords(a, "getaddrinfo", {"host", "port", "family", "type", "proto", "flags"},
                   2, 6, [&](std::size_t i, Obj v) {
        switch (i) {
            case 0: host = v; break;
            case 1: port = v; break;
            case 2: hints.ai_family = format_i(v); break;
            case 3: hints.ai_socktype = format_i(v); break;
            case 4: hints.ai_protocol = format_i(v); break;
            case 5: hints.ai_flags = format_i(v); break;
        }
    });
    // These are C strings, unlike the et and idna_converter arguments.
    std::string hostname, service;
    if (as_str(host)) hostname = idna_ascii(host);
    else if (is_kind(host, Kind::Bytes)) hostname = bytes_data(host);
    else if (host != None()) raise_new("TypeError", "getaddrinfo() argument 1 must be string or None");
    if (is_int(port) || !type_lookup(type_of(port), BELLA_NAME("__index__")).is_unset())
        service = as_str(str_of(int_index_of(port).get()).get())->text;
    else if (as_str(port)) service = utf8_with_errors(port, "strict");
    else if (is_kind(port, Kind::Bytes)) service = bytes_data(port);
    else if (port != None()) raise_new("OSError", "Int or String expected");

    auto results = resolve(host == None() ? nullptr : hostname.c_str(),
                           port == None() ? nullptr : service.c_str(), hints);
    Ref all = list_new({});
    for (auto* p = results.get(); p; p = p->ai_next) {
        Ref address = internet_tuple(p->ai_addr);
        Ref canonical = unicode_decode(p->ai_canonname ? p->ai_canonname : "", nullptr, nullptr);
        Ref item = tuple_new({Obj::small(p->ai_family), Obj::small(p->ai_socktype), Obj::small(p->ai_protocol),
                              canonical.get(), address.get()});
        list_append(all.get(), item.get());
    }
    return all;
}

Ref get_name_info(Obj, Args a) {
    tuple_args(a, "getnameinfo", 2, 2);
    int flags = format_i(a.pos(1));
    if (!is_kind(a.pos(0), Kind::Tuple)) raise_new("TypeError", "getnameinfo() argument 1 must be a tuple");
    auto address = tuple_fields(a.pos(0));
    if (address.npos < 2 || address.npos > 4 || !as_str(address.pos(0)))
        raise_new("TypeError", "getnameinfo(): illegal sockaddr argument");
    auto* host = string_data(address.pos(0));
    int port = format_i(address.pos(1));
    auto flow = address.npos > 2 ? bitfield_arg<32>(address.pos(2)) : 0;
    auto scope = address.npos > 3 ? bitfield_arg<32>(address.pos(3)) : 0;
    if (flow > 0xfffff) raise_new("OverflowError", "getnameinfo(): flowinfo must be 0-1048575.");

    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_DGRAM;
    hints.ai_flags = AI_NUMERICHOST;
    auto result = resolve(host, std::to_string(port).c_str(), hints);
    if (result->ai_next) raise_new("OSError", "sockaddr resolved to multiple addresses");
    if (result->ai_family == AF_INET && address.npos != 2)
        raise_new("OSError", "IPv4 sockaddr must be 2 tuple");
    if (result->ai_family == AF_INET6) {
        auto* v6 = reinterpret_cast<sockaddr_in6*>(result->ai_addr);
        v6->sin6_flowinfo = htonl(flow);
        v6->sin6_scope_id = scope;
    }
    char hbuf[NI_MAXHOST], pbuf[NI_MAXSERV];
    int error = ::getnameinfo(result->ai_addr, result->ai_addrlen, hbuf, sizeof(hbuf), pbuf, sizeof(pbuf), flags);
    if (error) lookup_error(error);
    Ref name = unicode_decode(hbuf, nullptr, nullptr);
    return tuple_new({name.get(), unicode_decode(pbuf, nullptr, nullptr).get()});
}

Ref get_hostname(Obj, Args a) {
    noargs(a, "_socket.gethostname");
    char name[1024];
    if (::gethostname(name, sizeof(name) - 1) < 0) os_error(errno);
    name[sizeof(name) - 1] = 0;
    return fs_string(name);
}

Ref set_hostname(Obj, Args a) {
    tuple_args(a, "sethostname", 1, 1);
    Ref name = is_kind(a.pos(0), Kind::Bytes) ? Ref::share(a.pos(0)) : fs_converter(a.pos(0));
    int result;
    {
        Buffer buffer(name.get());
        result = ::sethostname(buffer.data, buffer.length);
    }
    name = Ref{};
    if (result) os_error(errno);
    return none_ref();
}

Ref host_by_name(Obj, Args a) {
    auto name = host_arg(a, "gethostbyname");
    InternetAddress addr{};
    set_ip_address(name.c_str(), AF_INET, addr);
    return ip_text(AF_INET, &addr.v4.sin_addr);
}

// gethost_common. The pin uses glibc's reentrant calls, with a fixed
// scratch buffer. Its alias and address pointers may be unaligned.
template<bool Reverse>
Ref host_record(Obj, Args a) {
    auto name = host_arg(a, Reverse ? "gethostbyaddr" : "gethostbyname_ex");
    InternetAddress addr{};
    int family = set_ip_address(name.c_str(), Reverse ? AF_UNSPEC : AF_INET, addr);
    alignas(8) char buffer[16384];
    hostent storage, *result = nullptr;
    int error = 0;
    if constexpr (Reverse) {
        const void* ip = family == AF_INET ? static_cast<void*>(&addr.v4.sin_addr)
                                           : static_cast<void*>(&addr.v6.sin6_addr);
        ::gethostbyaddr_r(ip, family == AF_INET ? sizeof(in_addr) : sizeof(in6_addr), family,
                          &storage, buffer, sizeof(buffer) - 1, &result, &error);
    } else {
        ::gethostbyname_r(name.c_str(), &storage, buffer, sizeof(buffer) - 1, &result, &error);
    }
    if (!result) lookup_error(error, true);
    if (result->h_addrtype != family) os_error(EAFNOSUPPORT);
    Ref aliases = list_new({}), addresses = list_new({});
    for (char** p = result->h_aliases; p; ++p) {
        char* alias;
        std::memcpy(&alias, p, sizeof(alias));
        if (!alias) break;
        list_append(aliases.get(), unicode_decode(alias, nullptr, nullptr).get());
    }
    for (char** p = result->h_addr_list; ; ++p) {
        char* ip;
        std::memcpy(&ip, p, sizeof(ip));
        if (!ip) break;
        list_append(addresses.get(), ip_text(family, ip).get());
    }
    return tuple_new({unicode_decode(result->h_name, nullptr, nullptr).get(), aliases.get(), addresses.get()});
}

Ref service_by_name(Obj, Args a) {
    tuple_args(a, "getservbyname", 1, 2);
    auto* name = string_arg(a.pos(0), "getservbyname() argument 1");
    auto* proto = a.npos == 2 ? string_arg(a.pos(1), "getservbyname() argument 2") : nullptr;
    auto* result = ::getservbyname(name, proto);
    if (!result) raise_new("OSError", "service/proto not found");
    return int_from_i64(ntohs(result->s_port));
}

Ref service_by_port(Obj, Args a) {
    tuple_args(a, "getservbyport", 1, 2);
    int port = format_i(a.pos(0));
    auto* proto = a.npos == 2 ? string_arg(a.pos(1), "getservbyport() argument 2") : nullptr;
    if (port < 0 || port > 65535) raise_new("OverflowError", "getservbyport: port must be 0-65535.");
    auto* result = ::getservbyport(htons(port), proto);
    if (!result) raise_new("OSError", "port/proto not found");
    return unicode_decode(result->s_name, nullptr, nullptr);
}

Ref protocol_by_name(Obj, Args a) {
    tuple_args(a, "getprotobyname", 1, 1);
    auto* result = ::getprotobyname(string_arg(a.pos(0), "getprotobyname() argument 1"));
    if (!result) raise_new("OSError", "protocol not found");
    return int_from_i64(result->p_proto);
}

Ref inet_aton_call(Obj, Args a) {
    onearg(a, "_socket.inet_aton");
    if (!as_str(a.pos(0))) raise_new("TypeError", "inet_aton() argument must be str, not " + bad_argument_type(a.pos(0)));
    in_addr packed;
    if (!::inet_aton(string_data(a.pos(0)), &packed))
        raise_new("OSError", "illegal IP address string passed to inet_aton");
    return bytes_new({reinterpret_cast<char*>(&packed), sizeof(packed)});
}

Ref inet_ntoa_call(Obj, Args a) {
    onearg(a, "_socket.inet_ntoa");
    in_addr packed;
    {
        Buffer buf(a.pos(0));
        if (buf.length != sizeof(packed)) raise_new("OSError", "packed IP wrong length for inet_ntoa");
        std::memcpy(&packed, buf.data, sizeof(packed));
    }
    return str_new(::inet_ntoa(packed));
}

Ref inet_pton_call(Obj, Args a) {
    tuple_args(a, "inet_pton", 2, 2);
    int family = format_i(a.pos(0));
    auto* name = string_arg(a.pos(1), "inet_pton() argument 2");
    char packed[sizeof(in6_addr)];
    int result = ::inet_pton(family, name, packed);
    if (result < 0) os_error(errno);
    if (!result) raise_new("OSError", "illegal IP address string passed to inet_pton");
    if (family != AF_INET && family != AF_INET6) raise_new("OSError", "unknown address family");
    return bytes_new({packed, family == AF_INET ? sizeof(in_addr) : sizeof(in6_addr)});
}

Ref inet_ntop_call(Obj, Args a) {
    tuple_args(a, "inet_ntop", 2, 2);
    int family = format_i(a.pos(0));
    Buffer packed(a.pos(1));
    if (family != AF_INET && family != AF_INET6)
        raise_new("ValueError", "unknown address family " + std::to_string(family));
    if (std::size_t(packed.length) != (family == AF_INET ? sizeof(in_addr) : sizeof(in6_addr)))
        raise_new("ValueError", "invalid length of packed IP address string");
    return ip_text(family, packed.data);
}

Ref interfaces(Obj, Args a) {
    noargs(a, "_socket.if_nameindex");
    Ref all = list_new({});
    std::unique_ptr<struct if_nameindex, decltype(&::if_freenameindex)> names(::if_nameindex(), ::if_freenameindex);
    if (!names) os_error(errno);
    for (auto* p = names.get(); p->if_index; ++p) {
        Ref item = tuple_new({Obj::small(p->if_index), fs_string(p->if_name).get()});
        list_append(all.get(), item.get());
    }
    return all;
}

Ref interface_index(Obj, Args a) {
    onearg(a, "_socket.if_nametoindex");
    Ref name = fs_converter(a.pos(0));
    errno = ENODEV;
    auto index = ::if_nametoindex(bytes_data(name.get()).c_str());
    if (!index) os_error(errno);
    return int_from_i64(index);
}

Ref interface_name(Obj, Args a) {
    onearg(a, "_socket.if_indextoname");
    unsigned index = unsigned_arg(a.pos(0), UINT_MAX, "unsigned int");
    char name[IF_NAMESIZE + 1];
    errno = ENXIO;
    if (!::if_indextoname(index, name)) os_error(errno);
    return fs_string(name);
}

#define SOCKET_BYTE_ORDER(name, bits) {#name, [](Obj, Args a) -> Ref { \
    onearg(a, "_socket." #name); \
    return int_from_i64(name(unsigned_arg(a.pos(0), UINT##bits##_MAX, "uint" #bits "_t"))); }}

ClassObject* socket_class() {
    destroyer(Kind::Socket) = [](Object* o) { detail::free_object(static_cast<Socket*>(o)); };
    detail::traverser(Kind::Socket) = [](Object*, std::vector<Object*>&) {};  // the type and slots are Extensible's
    auto* c = builtin_type("_socket.socket", {types().object});
    c->name_prefix = 8;
    c->qualname = "socket";
    auto* make = new Builtin("__new__", socket_new, Obj::of(c), Binding::Function);
    make->owner = c;
    make->flags |= IMMORTAL;
    c->attrs.set(BELLA_NAME("__new__"), Obj::of(make));
    for (auto [name, fn] : std::initializer_list<Entry>{
             {"__repr__", socket_repr}, {"__init__", socket_init}, {"__del__", finalize},
             {"_accept", socket_accept}, {"bind", socket_bind}, {"close", socket_close},
             {"connect", socket_connect<false>}, {"connect_ex", socket_connect<true>},
             {"detach", detach}, {"fileno", fileno}, {"getpeername", socket_name<true>}, {"getsockname", socket_name<false>},
             {"getsockopt", socket_getsockopt}, {"listen", socket_listen},
             {"recv", socket_recv<false>}, {"recv_into", socket_recv_into<false>},
             {"recvfrom", socket_recv<true>}, {"recvfrom_into", socket_recv_into<true>},
             {"send", socket_send<false>}, {"sendall", socket_send<true>}, {"sendto", socket_sendto},
             {"setblocking", set_blocking}, {"getblocking", get_blocking},
             {"settimeout", set_timeout}, {"gettimeout", get_timeout},
             {"setsockopt", socket_setsockopt}, {"shutdown", socket_shutdown},
             {"recvmsg", socket_recvmsg<false>}, {"recvmsg_into", socket_recvmsg<true>}, {"sendmsg", socket_sendmsg},
             {"sendmsg_afalg", socket_sendmsg_afalg}}) {
        auto* f = new Builtin(name, fn, Obj{}, Binding::Method);
        f->owner = c;
        if (cpython_attribute_kind(c, name) == "wrapper_descriptor") f->cls = types().wrapper_descriptor;
        f->flags |= IMMORTAL;
        c->attrs.set(intern(name), Obj::of(f));
    }
    auto member = [c](const char* name, Ref (*get)(Obj)) {
        auto* d = new GetSet(name, c, get, nullptr);
        if (cpython_attribute_kind(c, name) == "member_descriptor") d->cls = types().member_descriptor;
        c->attrs.set(intern(name), Obj::of(d));
    };
    member("family", [](Obj s) { return int_from_i64(sock(s)->family); });
    member("type", [](Obj s) { return int_from_i64(sock(s)->type); });
    member("proto", [](Obj s) { return int_from_i64(sock(s)->proto); });
    member("timeout", [](Obj s) { return as_seconds(sock(s)->timeout); });
    c->attrs.set(BELLA_NAME("__doc__"), None());
    c->attrs.set(BELLA_NAME("__module__"), Obj::of(BELLA_NAME("_socket")));
    present_builtin_class(c);
    return c;
}
}  // namespace

std::size_t socket_object_size() { return sizeof(Socket); }

void fill_socket(Module* m) {
    auto put = [m](const char* name, Obj v) { dict_set(m->dict, Obj::of(intern(name)), v); };
    put("__doc__", cpython_doc("_socket"));
    for (auto [name, fn] : std::initializer_list<Entry>{
             {"gethostbyname", host_by_name}, {"gethostbyname_ex", host_record<false>},
             {"gethostbyaddr", host_record<true>}, {"gethostname", get_hostname}, {"sethostname", set_hostname},
             {"getservbyname", service_by_name}, {"getservbyport", service_by_port}, {"getprotobyname", protocol_by_name},
             {"close", module_close}, {"dup", duplicate}, {"socketpair", pair},
             SOCKET_BYTE_ORDER(ntohs, 16), SOCKET_BYTE_ORDER(ntohl, 32), SOCKET_BYTE_ORDER(htons, 16), SOCKET_BYTE_ORDER(htonl, 32),
             {"inet_aton", inet_aton_call}, {"inet_ntoa", inet_ntoa_call},
             {"inet_pton", inet_pton_call}, {"inet_ntop", inet_ntop_call},
             {"getaddrinfo", get_address_info}, {"getnameinfo", get_name_info},
             {"getdefaulttimeout", get_default}, {"setdefaulttimeout", set_default},
             {"if_nameindex", interfaces}, {"if_nametoindex", interface_index}, {"if_indextoname", interface_name},
             {"CMSG_LEN", socket_cmsg<false>}, {"CMSG_SPACE", socket_cmsg<true>}}) {
        Ref f = own(new Builtin(name, fn));
        put(name, f.get());
    }
    for (auto name : {"herror", "gaierror"}) {
        Ref bases = tuple_new({Obj::of(exception_class("OSError"))}), ns = dict_new();
        dict_set(static_cast<Dict*>(ns.get().object()), Obj::of(BELLA_NAME("__module__")), Obj::of(BELLA_NAME("socket")));
        Ref cls = invoke(Obj::of(types().type), {Obj::of(intern(name)), bases.get(), ns.get()});
        resolver_error(std::string_view(name) == "herror") = cls;
        put(name, cls.get());
    }
    put("error", Obj::of(exception_class("OSError")));
    put("timeout", Obj::of(exception_class("TimeoutError")));
    auto* c = socket_class();
    put("SocketType", Obj::of(c));
    put("socket", Obj::of(c));
#include "socket_constants.inc"
    Ref cap = capsule_new("_socket.CAPI");
    put("CAPI", cap.get());
}

}  // namespace bella
