// The system calls under runtime/prelude/posix.py. A primitive makes one call and gives back what it gave, or a negative
// errno; the arguments have been checked in Python, in posixmodule.c's words.
#include <dirent.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/random.h>
#include <sys/resource.h>
#include <sys/sendfile.h>
#include <grp.h>
#include <pty.h>
#include <signal.h>
#include <spawn.h>
#include <utmp.h>
#include <sched.h>
#include <sys/eventfd.h>
#include <sys/syscall.h>
#include <sys/timerfd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <sys/xattr.h>
#include <sys/times.h>
#include <sys/utsname.h>
#include <langinfo.h>
#include <libintl.h>
#include <pwd.h>
#include <unistd.h>

#include <clocale>
#include <cwchar>

#include <cerrno>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <pthread.h>
#include <algorithm>
#include <map>
#include <memory>
#include <new>
#include <string_view>
#include <vector>

#include "bella/runtime.hpp"

extern char** environ;

namespace bella {
namespace {
const char* text_of(Obj v) { return bytes_data(v).c_str(); }   // no null inside: the Python side checked
std::int64_t i64_of(Obj v) {
    std::int64_t out = 0;
    int_fits_i64(v, out);
    return out;
}
int int_of(Obj v) { return static_cast<int>(i64_of(v)); }
Ref failed() { return int_from_i64(-errno); }
Ref int_from_u64(std::uint64_t v) {              // PyLong_FromUnsignedLongLong
    if (v <= static_cast<std::uint64_t>(INT64_MAX)) return int_from_i64(static_cast<std::int64_t>(v));
    Ref half = int_from_i64(static_cast<std::int64_t>(v >> 1)), one = int_from_i64(1);
    Ref doubled = big_binary(BinOp::Add, half.get(), half.get());
    return v & 1 ? big_binary(BinOp::Add, doubled.get(), one.get()) : doubled;
}
Ref result(std::int64_t r) { return r < 0 ? failed() : int_from_i64(r); }

// PEP 475's loop, as posixmodule.c writes it around every call that can wait: `do r = call; while (r < 0 && errno == EINTR && !(async_err =
// PyErr_CheckSignals()));`. A call a signal interrupted runs the handlers (check_signals) and is made again; a handler that
// raises leaves from here as a PyError, and no OSError is made of the EINTR. That is all a primitive does about signals. The
// looks before a call that waits and when it is over (docs/DECISIONS.md 2026-11-11) are the Python side's, in the function
// that stands for CPython's C function (`_sys("look")`): the same primitives are called from the middle of _io's buffered
// objects, where CPython runs no handler but on EINTR, and where a handler that wrote to the same file would find it half
// updated. Nothing a primitive holds across the call may need a release that unwinding would skip.
template <class Call>
auto interruptible(Call call) -> decltype(call()) {
    for (;;) {
        auto r = call();
        if (!(r < 0 && errno == EINTR)) return r;
        check_signals();
    }
}

// a directory's descriptor for the *at calls: an optional last argument, AT_FDCWD without it (or with None)
int dir_fd_of(Args a, std::size_t i) { return a.npos > i && is_int(a.pos(i)) ? int_of(a.pos(i)) : AT_FDCWD; }
Ref stat_fields(const struct stat& st);
Ref p_stat(Args a) {                             // (path or descriptor, follow_symlinks[, dir_fd]): fstat, or fstatat; one call (os.stat, FileIO)
    struct stat st{};
    int r;
    if (is_int(a.pos(0))) r = fstat(int_of(a.pos(0)), &st);
    else r = fstatat(dir_fd_of(a, 2), text_of(a.pos(0)), &st, truth(a.pos(1)) ? 0 : AT_SYMLINK_NOFOLLOW);
    if (r != 0) return failed();
    return stat_fields(st);
}
Ref p_fstat(Args a) {                            // (fd): os_fstat_impl, again after a signal (os.stat(fd) and _Py_fstat_noraise are one call)
    struct stat st{};
    if (interruptible([&] { return fstat(int_of(a.pos(0)), &st); }) != 0) return failed();
    return stat_fields(st);
}
Ref stat_fields(const struct stat& st) {
    Ref fields[] = {int_from_u64(st.st_mode), int_from_u64(st.st_ino), int_from_u64(st.st_dev), int_from_u64(st.st_nlink), int_from_u64(st.st_uid),
                    int_from_u64(st.st_gid), int_from_i64(st.st_size), int_from_i64(st.st_atim.tv_sec), int_from_i64(st.st_atim.tv_nsec),
                    int_from_i64(st.st_mtim.tv_sec), int_from_i64(st.st_mtim.tv_nsec), int_from_i64(st.st_ctim.tv_sec), int_from_i64(st.st_ctim.tv_nsec),
                    int_from_i64(st.st_blksize), int_from_i64(st.st_blocks), int_from_u64(st.st_rdev)};
    std::vector<Obj> out;
    out.reserve(std::size(fields));
    for (Ref& f : fields) out.push_back(f.release());
    return tuple_steal(std::move(out));
}
Ref p_getcwd(Args) {
    std::string buf(PATH_MAX, '\0');
    if (getcwd(buf.data(), buf.size()) == nullptr) return failed();
    return bytes_new(buf.c_str());
}
Ref p_listdir(Args a) {                          // _posix_listdir: readdir's order, without . and ..
    bool by_fd = is_int(a.pos(0));
    DIR* d;
    if (by_fd) {
        int fd = int_of(a.pos(0));               // a duplicate, which closedir closes
        d = fdopendir(fd);
        if (d == nullptr) {
            int saved = errno;
            close(fd);
            errno = saved;
        }
    } else {
        d = opendir(text_of(a.pos(0)));
    }
    if (d == nullptr) return failed();
    Ref names = list_new({});
    while (true) {
        errno = 0;
        dirent* e = readdir(d);
        if (e == nullptr) break;
        std::string_view n(e->d_name);
        if (n == "." || n == "..") continue;
        Ref item = bytes_new(n);
        list_append(names.get(), item.get());
    }
    int saved = errno;
    if (by_fd) rewinddir(d);                     // the duplicate shares the offset
    closedir(d);
    if (saved != 0) return int_from_i64(-saved);
    return names;
}
Ref p_dup(Args a) { return result(fcntl(int_of(a.pos(0)), F_DUPFD_CLOEXEC, 0)); }   // _Py_dup: not inheritable
Ref p_rmdir(Args a) { return result(unlinkat(dir_fd_of(a, 1), text_of(a.pos(0)), AT_REMOVEDIR)); }   // (path[, dir_fd])
Ref p_unlink(Args a) { return result(unlinkat(dir_fd_of(a, 1), text_of(a.pos(0)), 0)); }
// os.scandir's directory streams, by number: opendir of a path, or fdopendir of a descriptor (a duplicate, which closedir
// closes); readdir's next entry that is neither . nor .., as (name, d_ino, kind), kind being 1 for a directory, 2 for a regular
// file, 3 for a link, 4 for anything else and 0 where the file system does not say (DT_UNKNOWN); closedir, after rewinddir
// for a descriptor's, whose offset the duplicate shares
std::vector<DIR*>& dir_streams() {
    static std::vector<DIR*> open;
    return open;
}
Ref p_opendir(Args a) {
    DIR* d;
    if (is_int(a.pos(0))) {
        int fd = int_of(a.pos(0));
        d = fdopendir(fd);
        if (d == nullptr) {
            int saved = errno;
            close(fd);
            errno = saved;
        }
    } else {
        d = opendir(text_of(a.pos(0)));
    }
    if (d == nullptr) return failed();
    auto& streams = dir_streams();
    for (std::size_t i = 0; i < streams.size(); ++i)
        if (streams[i] == nullptr) {
            streams[i] = d;
            return int_from_i64(static_cast<std::int64_t>(i));
        }
    streams.push_back(d);
    return int_from_i64(static_cast<std::int64_t>(streams.size() - 1));
}
Ref p_readdir(Args a) {
    DIR* d = dir_streams().at(static_cast<std::size_t>(int_of(a.pos(0))));
    while (true) {
        errno = 0;
        dirent* e = readdir(d);
        if (e == nullptr) return errno != 0 ? failed() : none_ref();
        std::string_view n(e->d_name);
        if (n == "." || n == "..") continue;
        int kind = e->d_type == DT_UNKNOWN ? 0 : e->d_type == DT_DIR ? 1 : e->d_type == DT_REG ? 2 : e->d_type == DT_LNK ? 3 : 4;
        Ref name = bytes_new(n), ino = int_from_u64(e->d_ino), k = int_from_i64(kind);
        return tuple_new({name.get(), ino.get(), k.get()});
    }
}
Ref p_closedir(Args a) {
    DIR*& slot = dir_streams().at(static_cast<std::size_t>(int_of(a.pos(0))));
    if (slot != nullptr) {
        if (truth(a.pos(1))) rewinddir(slot);
        closedir(slot);
        slot = nullptr;
    }
    return int_from_i64(0);
}
// The functions that name an entry take a directory's descriptor for each name, or None for the working directory (AT_FDCWD,
// which is what the plain call means): mkdirat, renameat, faccessat, readlinkat, symlinkat, linkat
Ref p_mkdir(Args a) { return result(mkdirat(dir_fd_of(a, 2), text_of(a.pos(0)), static_cast<mode_t>(int_of(a.pos(1))))); }   // (path, mode[, dir_fd])
Ref p_rename(Args a) { return result(renameat(dir_fd_of(a, 2), text_of(a.pos(0)), dir_fd_of(a, 3), text_of(a.pos(1)))); }   // (src, dst[, src_dir_fd, dst_dir_fd])
Ref p_chdir(Args a) {
    if (is_int(a.pos(0))) return result(fchdir(int_of(a.pos(0))));
    return result(chdir(text_of(a.pos(0))));
}
Ref p_access(Args a) {                           // (path, mode[, dir_fd, effective_ids, follow_symlinks]): os_access_impl
    int dir_fd = dir_fd_of(a, 2);
    bool effective = a.npos > 3 && truth(a.pos(3));
    bool follow = a.npos <= 4 || truth(a.pos(4));
    if (dir_fd != AT_FDCWD || effective || !follow)
        return result(faccessat(dir_fd, text_of(a.pos(0)), int_of(a.pos(1)), (follow ? 0 : AT_SYMLINK_NOFOLLOW) | (effective ? AT_EACCESS : 0)));
    return result(access(text_of(a.pos(0)), int_of(a.pos(1))));
}
Ref p_readlink(Args a) {
    std::string buf(PATH_MAX, '\0');
    ssize_t n = readlinkat(dir_fd_of(a, 1), text_of(a.pos(0)), buf.data(), buf.size());   // (path[, dir_fd])
    if (n < 0) return failed();
    return bytes_new(std::string_view(buf.data(), static_cast<std::size_t>(n)));
}
Ref p_symlink(Args a) { return result(symlinkat(text_of(a.pos(0)), dir_fd_of(a, 2), text_of(a.pos(1)))); }   // (src, dst[, dir_fd])
Ref p_link(Args a) {                             // (src, dst, follow_symlinks[, src_dir_fd, dst_dir_fd])
    return result(linkat(dir_fd_of(a, 3), text_of(a.pos(0)), dir_fd_of(a, 4), text_of(a.pos(1)), truth(a.pos(2)) ? AT_SYMLINK_FOLLOW : 0));
}
Ref p_open(Args a) {                             // _Py_open's: not inheritable (PEP 446), and again after a signal
    int fd = interruptible([&] { return openat(dir_fd_of(a, 3), text_of(a.pos(0)), int_of(a.pos(1)) | O_CLOEXEC, static_cast<mode_t>(int_of(a.pos(2)))); });   // (path, flags, mode[, dir_fd])
    return result(fd);
}
Ref p_close(Args a) { return result(close(int_of(a.pos(0)))); }
// copying between descriptors in the kernel: each again after a signal, as os_copy_file_range_impl and os_sendfile_impl loop
Ref p_copy_file_range(Args a) {                  // (src, dst, count, offset_src or None, offset_dst or None)
    off_t in = 0, out = 0;
    off_t* from = a.pos(3) == None() ? nullptr : &in;
    off_t* to = a.pos(4) == None() ? nullptr : &out;
    if (from != nullptr) in = static_cast<off_t>(i64_of(a.pos(3)));
    if (to != nullptr) out = static_cast<off_t>(i64_of(a.pos(4)));
    ssize_t r = interruptible([&] { return copy_file_range(int_of(a.pos(0)), from, int_of(a.pos(1)), to, static_cast<std::size_t>(i64_of(a.pos(2))), 0); });
    return result(r);
}
Ref p_sendfile(Args a) {                         // (out_fd, in_fd, offset or None, count): with no offset the input's own position moves
    off_t offset = 0;
    off_t* at = a.pos(2) == None() ? nullptr : &offset;
    if (at != nullptr) offset = static_cast<off_t>(i64_of(a.pos(2)));
    ssize_t r = interruptible([&] { return sendfile(int_of(a.pos(0)), int_of(a.pos(1)), at, static_cast<std::size_t>(i64_of(a.pos(3)))); });
    return result(r);
}
Ref p_utime(Args a) {                            // (path or descriptor, None for now or (a_sec, a_nsec, m_sec, m_nsec), dir_fd or None, follow_symlinks)
    timespec ts[2]{};
    timespec* when = nullptr;
    if (a.pos(1) != None()) {
        auto& t = static_cast<Tuple*>(a.pos(1).object())->items;
        ts[0].tv_sec = static_cast<time_t>(i64_of(t[0]));
        ts[0].tv_nsec = static_cast<long>(i64_of(t[1]));
        ts[1].tv_sec = static_cast<time_t>(i64_of(t[2]));
        ts[1].tv_nsec = static_cast<long>(i64_of(t[3]));
        when = ts;
    }
    if (is_int(a.pos(0))) return result(futimens(int_of(a.pos(0)), when));   // utime_fd
    return result(utimensat(dir_fd_of(a, 2), text_of(a.pos(0)), when, truth(a.pos(3)) ? 0 : AT_SYMLINK_NOFOLLOW));   // utime_dir_fd, utime_nofollow_symlinks, utime_default
}
// The extended attributes: (operation, path or descriptor, follow_symlinks[, name[, value, flags]]). "get" and "list" grow
// their buffer as CPython's do (a first size, then the system's maximum); "list" gives the names as bytes.
Ref p_xattr(Args a) {
    const std::string op = bytes_data(a.pos(0));
    bool by_fd = is_int(a.pos(1)), follow = truth(a.pos(2));
    int fd = by_fd ? int_of(a.pos(1)) : -1;
    const char* path = by_fd ? nullptr : text_of(a.pos(1));
    if (op == "list") {
        for (std::size_t size : {std::size_t{256}, std::size_t{XATTR_LIST_MAX}}) {
            std::string buffer(size, '\0');
            ssize_t n = by_fd ? flistxattr(fd, buffer.data(), size) : follow ? listxattr(path, buffer.data(), size) : llistxattr(path, buffer.data(), size);
            if (n < 0) {
                if (errno == ERANGE && size == 256) continue;
                return failed();
            }
            Ref names = list_new({});
            for (std::size_t start = 0, i = 0; i < static_cast<std::size_t>(n); ++i)
                if (buffer[i] == '\0') {
                    Ref name = bytes_new(std::string_view(buffer.data() + start, i - start));
                    list_append(names.get(), name.get());
                    start = i + 1;
                }
            return names;
        }
    }
    const char* name = text_of(a.pos(3));
    if (op == "get") {
        for (std::size_t size : {std::size_t{128}, std::size_t{XATTR_SIZE_MAX}}) {
            std::string buffer(size, '\0');
            ssize_t n = by_fd ? fgetxattr(fd, name, buffer.data(), size) : follow ? getxattr(path, name, buffer.data(), size) : lgetxattr(path, name, buffer.data(), size);
            if (n < 0) {
                if (errno == ERANGE && size == 128) continue;
                return failed();
            }
            return bytes_new(std::string_view(buffer.data(), static_cast<std::size_t>(n)));
        }
    }
    if (op == "set") {
        const std::string& value = bytes_data(a.pos(4));
        int flags = int_of(a.pos(5));
        return result(by_fd ? fsetxattr(fd, name, value.data(), value.size(), flags) : follow ? setxattr(path, name, value.data(), value.size(), flags)
                                                                                           : lsetxattr(path, name, value.data(), value.size(), flags));
    }
    return result(by_fd ? fremovexattr(fd, name) : follow ? removexattr(path, name) : lremovexattr(path, name));
}
Ref p_chmod(Args a) {                            // (path or descriptor, mode, dir_fd or None, follow_symlinks): os_chmod_impl's three calls
    mode_t mode = static_cast<mode_t>(int_of(a.pos(1)));
    if (is_int(a.pos(0))) return result(fchmod(int_of(a.pos(0)), mode));   // one call: os.fchmod's loop is p_fchmod's
    bool follow = truth(a.pos(3));
    if (is_int(a.pos(2)) || !follow) return result(fchmodat(dir_fd_of(a, 2), text_of(a.pos(0)), mode, follow ? 0 : AT_SYMLINK_NOFOLLOW));
    return result(chmod(text_of(a.pos(0)), mode));
}
Ref p_fchmod(Args a) {                           // (fd, mode): os_fchmod_impl, again after a signal
    mode_t mode = static_cast<mode_t>(int_of(a.pos(1)));
    return result(interruptible([&] { return fchmod(int_of(a.pos(0)), mode); }));
}
Ref p_read(Args a) {
    std::size_t length = static_cast<std::size_t>(i64_of(a.pos(1)));
    std::unique_ptr<char[]> buf;
    try {
        buf = std::make_unique_for_overwrite<char[]>(length);   // as the C's, not touched before the call fills it
    } catch (const std::bad_alloc&) {
        raise_new("MemoryError", "");
    }
    ssize_t n = interruptible([&] { return read(int_of(a.pos(0)), buf.get(), length); });
    if (n < 0) return failed();
    return bytes_new(std::string_view(buf.get(), static_cast<std::size_t>(n)));
}
Ref p_write(Args a) {
    const std::string& data = bytes_data(a.pos(1));
    ssize_t n = interruptible([&] { return write(int_of(a.pos(0)), data.data(), data.size()); });   // the octets as they are at each call: a handler ran between two
    return result(n);
}
Ref p_lseek(Args a) { return result(lseek(int_of(a.pos(0)), i64_of(a.pos(1)), int_of(a.pos(2)))); }
Ref p_isatty(Args a) { return int_from_i64(isatty(int_of(a.pos(0)))); }
Ref p_ftruncate(Args a) { return result(ftruncate(int_of(a.pos(0)), i64_of(a.pos(1)))); }
// ---- what only computes (C-7-66): the C library's own reading of a wait status, and of a device number
Ref p_wstatus(Args a) {                          // (which, status): the W* macros, by their first letters after the W
    const std::string& which = bytes_data(a.pos(0));
    int status = int_of(a.pos(1));
    int r = which == "IFEXITED" ? WIFEXITED(status) : which == "EXITSTATUS" ? WEXITSTATUS(status) : which == "IFSIGNALED" ? WIFSIGNALED(status)
          : which == "TERMSIG" ? WTERMSIG(status) : which == "COREDUMP" ? WCOREDUMP(status) : which == "IFSTOPPED" ? WIFSTOPPED(status)
          : which == "STOPSIG" ? WSTOPSIG(status) : WIFCONTINUED(status);
    return int_from_i64(r);
}
Ref p_dev(Args a) {                              // (b"major" | b"minor", dev) or (b"make", major, minor): numbers as 64 bits, signed
    const std::string& which = bytes_data(a.pos(0));
    if (which == "make")
        return int_from_u64(makedev(static_cast<unsigned>(static_cast<std::uint64_t>(i64_of(a.pos(1)))), static_cast<unsigned>(static_cast<std::uint64_t>(i64_of(a.pos(2))))));
    dev_t dev = static_cast<dev_t>(i64_of(a.pos(1)));
    return int_from_u64(which == "major" ? major(dev) : minor(dev));
}
// ---- starting a program and waiting for it (C-7-74)
namespace {
std::vector<char*> c_strings(Obj tuple) {        // a tuple of bytes as a NULL-terminated array; the bytes outlive the call
    auto& items = static_cast<Tuple*>(tuple.object())->items;
    std::vector<char*> out;
    out.reserve(items.size() + 1);
    for (Obj item : items) out.push_back(const_cast<char*>(bytes_data(item).c_str()));
    out.push_back(nullptr);
    return out;
}
// one file action as the Python side parsed it, (0, fd, path, oflag, mode), (1, fd) or (2, fd, fd2): what adding it says
int add_action(posix_spawn_file_actions_t* actions, Obj action) {
    auto& a = static_cast<Tuple*>(action.object())->items;
    int tag = int_of(a[0]);
    if (tag == 0) return posix_spawn_file_actions_addopen(actions, int_of(a[1]), text_of(a[2]), int_of(a[3]), static_cast<mode_t>(i64_of(a[4])));
    if (tag == 1) return posix_spawn_file_actions_addclose(actions, int_of(a[1]));
    return posix_spawn_file_actions_adddup2(actions, int_of(a[1]), int_of(a[2]));
}
bool signal_set(Obj numbers, sigset_t* set) {    // None for a set not given
    sigemptyset(set);
    if (numbers == None()) return false;
    for (Obj n : static_cast<Tuple*>(numbers.object())->items) sigaddset(set, int_of(n));
    return true;
}
}  // namespace
// (b"action", action): the error of adding it, 0 for none. (b"sigaddset", number): whether the C library takes the number.
// (b"spawn" or b"spawnp", path, argv, env or None, actions or None, pgroup or None, resetids, sigmask or None, sigdef or None,
// policy or None, priority or None): (0, pid), (1, the error of setting an attribute), (2, the error of posix_spawn itself)
Ref p_spawn(Args a) {
    const std::string& which = bytes_data(a.pos(0));
    if (which == "action") {
        posix_spawn_file_actions_t probe;
        if (int e = posix_spawn_file_actions_init(&probe)) return int_from_i64(e);
        int e = add_action(&probe, a.pos(1));
        posix_spawn_file_actions_destroy(&probe);
        return int_from_i64(e);
    }
    if (which == "sigaddset") {
        sigset_t set;
        sigemptyset(&set);
        return int_from_i64(sigaddset(&set, int_of(a.pos(1))) != 0 ? errno : 0);
    }
    auto answer = [](int kind, std::int64_t value) {
        Ref k = int_from_i64(kind), v = int_from_i64(value);
        return tuple_new({k.get(), v.get()});
    };
    std::vector<char*> argv = c_strings(a.pos(2));
    std::vector<char*> env;
    char** envp = ::environ;                     // env None: the program's own, as it is now
    if (a.pos(3) != None()) {
        env = c_strings(a.pos(3));
        envp = env.data();
    }
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_t* actionsp = nullptr;
    if (a.pos(4) != None()) {
        if (int e = posix_spawn_file_actions_init(&actions)) return answer(1, e);
        actionsp = &actions;
        for (Obj action : static_cast<Tuple*>(a.pos(4).object())->items)
            if (int e = add_action(actionsp, action)) {
                posix_spawn_file_actions_destroy(actionsp);
                return answer(1, e);
            }
    }
    posix_spawnattr_t attr;
    int error = posix_spawnattr_init(&attr);
    short flags = 0;
    sigset_t set;
    if (error == 0 && a.pos(5) != None()) {
        error = posix_spawnattr_setpgroup(&attr, static_cast<pid_t>(int_of(a.pos(5))));
        flags |= POSIX_SPAWN_SETPGROUP;
    }
    if (truth(a.pos(6))) flags |= POSIX_SPAWN_RESETIDS;
    if (error == 0 && signal_set(a.pos(7), &set)) {
        error = posix_spawnattr_setsigmask(&attr, &set);
        flags |= POSIX_SPAWN_SETSIGMASK;
    }
    if (error == 0 && signal_set(a.pos(8), &set)) {
        error = posix_spawnattr_setsigdefault(&attr, &set);
        flags |= POSIX_SPAWN_SETSIGDEF;
    }
    if (error == 0 && a.pos(10) != None()) {     // a scheduler: the policy if one is given, then the parameters
        if (a.pos(9) != None()) {
            error = posix_spawnattr_setschedpolicy(&attr, int_of(a.pos(9)));
            flags |= POSIX_SPAWN_SETSCHEDULER;
        }
        if (error == 0) {
            sched_param param{};
            param.sched_priority = int_of(a.pos(10));
            error = posix_spawnattr_setschedparam(&attr, &param);
            flags |= POSIX_SPAWN_SETSCHEDPARAM;
        }
    }
    if (error == 0) error = posix_spawnattr_setflags(&attr, flags);
    pid_t pid = 0;
    int spawned = 0;
    if (error == 0)
        spawned = which == "spawnp" ? posix_spawnp(&pid, text_of(a.pos(1)), actionsp, &attr, argv.data(), envp)
                                    : posix_spawn(&pid, text_of(a.pos(1)), actionsp, &attr, argv.data(), envp);
    if (actionsp != nullptr) posix_spawn_file_actions_destroy(actionsp);
    posix_spawnattr_destroy(&attr);
    if (error != 0) return answer(1, error);
    if (spawned != 0) return answer(2, spawned);
    return answer(0, pid);
}
// (b"wait"), (b"waitpid", pid, options): (pid, status); (b"waitid", idtype, id, options): None where nothing is reported, else
// si_pid, si_uid, si_signo, si_status, si_code. Again after a signal; an error as a number
Ref p_wait(Args a) {
    const std::string& which = bytes_data(a.pos(0));
    if (which == "waitid") {
        siginfo_t si;
        si.si_pid = 0;
        int r = interruptible([&] { return waitid(static_cast<idtype_t>(int_of(a.pos(1))), static_cast<id_t>(int_of(a.pos(2))), &si, int_of(a.pos(3))); });
        if (r < 0) return failed();
        if (si.si_pid == 0) return none_ref();
        Ref p = int_from_i64(si.si_pid), u = int_from_u64(si.si_uid), g = int_from_i64(si.si_signo), s = int_from_i64(si.si_status), c = int_from_i64(si.si_code);
        return tuple_new({p.get(), u.get(), g.get(), s.get(), c.get()});
    }
    int status = 0;
    pid_t pid = interruptible([&] { return which == "wait" ? wait(&status) : waitpid(static_cast<pid_t>(int_of(a.pos(1))), &status, int_of(a.pos(2))); });
    if (pid < 0) return failed();
    Ref p = int_from_i64(pid), s = int_from_i64(status);
    return tuple_new({p.get(), s.get()});
}
Ref p_system(Args a) { return int_from_i64(system(text_of(a.pos(0)))); }   // os_system_impl: what system() gives, as it is
// os_kill_impl and os_killpg_impl: (pid or pgid, signal). The number goes to the system as it is: 32 and 33 too, which the C
// library's raise() refuses and kill() sends
Ref p_kill(Args a) { return result(kill(static_cast<pid_t>(int_of(a.pos(0))), int_of(a.pos(1)))); }
Ref p_killpg(Args a) { return result(killpg(static_cast<pid_t>(int_of(a.pos(0))), int_of(a.pos(1)))); }
// what a prelude's function does where its C does: PyErr_CheckSignals itself ("check"), and the look when a call that sent a
// signal or waited is over ("look": the evaluation loop's after a call of a C function, _CHECK_PERIODIC_AT_END); "look_lean" is
// a lean build's before a call that may wait
Ref p_check(Args) {
    check_signals();
    return none_ref();
}
Ref p_look(Args) {
    look_if_noted();
    return none_ref();
}
Ref p_look_lean(Args) {
    look_if_lean();
    return none_ref();
}
// (path or descriptor, argv, env or None): execv, execve, fexecve. It comes back only to say why not
Ref p_exec(Args a) {
    std::vector<char*> argv = c_strings(a.pos(1));
    if (a.pos(2) == None()) {
        execv(text_of(a.pos(0)), argv.data());
    } else {
        std::vector<char*> env = c_strings(a.pos(2));
        if (is_int(a.pos(0))) fexecve(int_of(a.pos(0)), argv.data(), env.data());
        else execve(text_of(a.pos(0)), argv.data(), env.data());
    }
    return failed();
}
Ref p_abort(Args) { std::abort(); }              // os_abort_impl: no buffer is written out, no hook runs
// ---- pseudo-terminals, and the process moved elsewhere (C-7-72): (which, ...)
Ref p_tty(Args a) {
    const std::string& which = bytes_data(a.pos(0));
    if (which == "openpty") {                    // os_openpty_impl: neither end is inherited
        int master = -1, slave = -1;
        if (openpty(&master, &slave, nullptr, nullptr, nullptr) != 0) return failed();
        for (int fd : {master, slave}) {
            int flags = fcntl(fd, F_GETFD);
            if (flags < 0 || fcntl(fd, F_SETFD, flags | FD_CLOEXEC) < 0) {
                int error = errno;
                close(master);
                close(slave);
                errno = error;
                return failed();
            }
        }
        Ref m = int_from_i64(master), s = int_from_i64(slave);
        return tuple_new({m.get(), s.get()});
    }
    if (which == "posix_openpt") return result(posix_openpt(int_of(a.pos(1)) | O_CLOEXEC));
    int fd = int_of(a.pos(1));
    if (which == "ttyname" || which == "ptsname") {   // the name as bytes; ttyname_r and ptsname_r give the error as their value
        long size = which == "ttyname" ? sysconf(_SC_TTY_NAME_MAX) : PATH_MAX + 1;
        if (size == -1) return failed();
        std::string name(static_cast<std::size_t>(size), '\0');
        int error = which == "ttyname" ? ttyname_r(fd, name.data(), name.size()) : ptsname_r(fd, name.data(), name.size());
        if (error != 0) {
            errno = error;
            return failed();
        }
        return bytes_new(std::string_view(name.c_str()));
    }
    if (which == "grantpt") {                    // os_grantpt_impl: SIGCHLD is the default's while a helper may run
        struct sigaction dfl{}, saved{};
        dfl.sa_handler = SIG_DFL;
        sigaction(SIGCHLD, &dfl, &saved);
        int r = grantpt(fd);
        int error = errno;
        sigaction(SIGCHLD, &saved, nullptr);
        errno = error;
        return result(r);
    }
    if (which == "unlockpt") return result(unlockpt(fd));
    if (which == "login_tty") return result(login_tty(fd));
    if (which == "tcgetpgrp") return result(tcgetpgrp(fd));
    if (which == "tcsetpgrp") return result(tcsetpgrp(fd, static_cast<pid_t>(int_of(a.pos(2)))));
    if (which == "unshare") return result(unshare(fd));
    return result(setns(fd, int_of(a.pos(2))));  // setns
}
Ref p_chroot(Args a) { return result(chroot(text_of(a.pos(0)))); }
// ---- setting what the process is: its ids, its groups, its process group, session and priority (C-7-71)
// (which, ...): an id is -1 ("leave it") or 32 bits, as the Python side's converter left it
Ref p_setid(Args a) {
    const std::string& which = bytes_data(a.pos(0));
    auto id = [&](std::size_t i) { return static_cast<unsigned>(i64_of(a.pos(i))); };
    static_assert(sizeof(uid_t) == sizeof(unsigned) && sizeof(gid_t) == sizeof(unsigned));
    if (which == "setuid") return result(setuid(id(1)));
    if (which == "seteuid") return result(seteuid(id(1)));
    if (which == "setgid") return result(setgid(id(1)));
    if (which == "setegid") return result(setegid(id(1)));
    if (which == "setreuid") return result(setreuid(id(1), id(2)));
    if (which == "setregid") return result(setregid(id(1), id(2)));
    if (which == "setresuid") return result(setresuid(id(1), id(2), id(3)));
    if (which == "setresgid") return result(setresgid(id(1), id(2), id(3)));
    if (which == "setpgid") return result(setpgid(int_of(a.pos(1)), int_of(a.pos(2))));
    if (which == "setpgrp") return result(setpgrp());
    if (which == "setsid") return result(setsid() < 0 ? -1 : 0);
    if (which == "setpriority")
        return result(setpriority(static_cast<__priority_which_t>(int_of(a.pos(1))), static_cast<id_t>(int_of(a.pos(2))), int_of(a.pos(3))) == -1 ? -1 : 0);
    if (which == "initgroups") return result(initgroups(text_of(a.pos(1)), id(2)));
    auto& items = static_cast<Tuple*>(a.pos(1).object())->items;   // setgroups: (the ids)
    std::vector<gid_t> groups;
    groups.reserve(items.size());
    for (Obj item : items) groups.push_back(static_cast<gid_t>(i64_of(item)));
    return result(setgroups(groups.size(), groups.data()));
}
// ---- timers that are descriptors, the scheduler, and a few of the process's names (C-7-70)
// timerfd: (b"create", clockid, flags), (b"get", fd), (b"set", fd, flags, seconds, nanoseconds, interval seconds, interval
// nanoseconds). What is left and the interval come back as four ints: seconds, nanoseconds, seconds, nanoseconds
Ref p_timerfd(Args a) {
    const std::string& which = bytes_data(a.pos(0));
    if (which == "create") return result(timerfd_create(int_of(a.pos(1)), int_of(a.pos(2)) | TFD_CLOEXEC));   // PEP 446
    itimerspec now{};
    if (which == "get") {
        if (timerfd_gettime(int_of(a.pos(1)), &now) != 0) return failed();
    } else {
        itimerspec next{};
        next.it_value.tv_sec = static_cast<time_t>(i64_of(a.pos(3)));
        next.it_value.tv_nsec = static_cast<long>(i64_of(a.pos(4)));
        next.it_interval.tv_sec = static_cast<time_t>(i64_of(a.pos(5)));
        next.it_interval.tv_nsec = static_cast<long>(i64_of(a.pos(6)));
        if (timerfd_settime(int_of(a.pos(1)), int_of(a.pos(2)), &next, &now) != 0) return failed();
    }
    Ref s = int_from_i64(now.it_value.tv_sec), ns = int_from_i64(now.it_value.tv_nsec);
    Ref is = int_from_i64(now.it_interval.tv_sec), ins = int_from_i64(now.it_interval.tv_nsec);
    return tuple_new({s.get(), ns.get(), is.get(), ins.get()});
}
// the scheduler: (which, ...). A priority may be any int, so the two limits come back beside errno: (errno, value)
Ref p_sched(Args a) {
    const std::string& which = bytes_data(a.pos(0));
    if (which == "max" || which == "min") {
        errno = 0;
        int value = which == "max" ? sched_get_priority_max(int_of(a.pos(1))) : sched_get_priority_min(int_of(a.pos(1)));
        Ref e = int_from_i64(value == -1 ? errno : 0), v = int_from_i64(value);
        return tuple_new({e.get(), v.get()});
    }
    pid_t pid = static_cast<pid_t>(int_of(a.pos(1)));
    if (which == "getscheduler") return result(sched_getscheduler(pid));
    if (which == "setscheduler") {
        sched_param param{};
        param.sched_priority = int_of(a.pos(3));
        return result(sched_setscheduler(pid, int_of(a.pos(2)), &param) == -1 ? -1 : 0);
    }
    if (which == "getparam") {                   // the priority in a tuple, an error as a number
        sched_param param{};
        if (sched_getparam(pid, &param) != 0) return failed();
        Ref v = int_from_i64(param.sched_priority);
        return tuple_new({v.get()});
    }
    if (which == "setparam") {
        sched_param param{};
        param.sched_priority = int_of(a.pos(2));
        return result(sched_setparam(pid, &param) != 0 ? -1 : 0);
    }
    if (which == "interval") {                   // sched_rr_get_interval: (seconds, nanoseconds)
        timespec interval{};
        if (sched_rr_get_interval(pid, &interval) != 0) return failed();
        Ref s = int_from_i64(interval.tv_sec), ns = int_from_i64(interval.tv_nsec);
        return tuple_new({s.get(), ns.get()});
    }
    if (which == "getaffinity") {                // os_sched_getaffinity_impl: a set too small is EINVAL, and is doubled
        int ncpus = 64;
        for (;;) {
            std::size_t setsize = CPU_ALLOC_SIZE(ncpus);
            cpu_set_t* mask = CPU_ALLOC(ncpus);
            if (mask == nullptr) raise_new("MemoryError", "");
            if (sched_getaffinity(pid, setsize, mask) == 0) {
                Ref out = list_new({});
                int count = CPU_COUNT_S(setsize, mask);
                for (int cpu = 0; count != 0; ++cpu)
                    if (CPU_ISSET_S(cpu, setsize, mask)) {
                        --count;
                        Ref n = int_from_i64(cpu);
                        list_append(out.get(), n.get());
                    }
                CPU_FREE(mask);
                return out;
            }
            CPU_FREE(mask);
            if (errno != EINVAL) return failed();
            if (ncpus > INT_MAX / 2) raise_new("OverflowError", "could not allocate a large enough CPU set");
            ncpus *= 2;
        }
    }
    // setaffinity: (pid, the CPU numbers, each checked by the Python side): a set that grows as os_sched_setaffinity_impl's does
    auto& cpus = static_cast<Tuple*>(a.pos(2).object())->items;
    int ncpus = 64;
    for (Obj item : cpus) {
        std::int64_t cpu = i64_of(item);
        while (ncpus <= cpu) ncpus = ncpus > INT_MAX / 2 ? static_cast<int>(cpu) + 1 : ncpus * 2;
    }
    std::size_t setsize = CPU_ALLOC_SIZE(ncpus);
    cpu_set_t* mask = CPU_ALLOC(ncpus);
    if (mask == nullptr) raise_new("MemoryError", "");
    CPU_ZERO_S(setsize, mask);
    for (Obj item : cpus) CPU_SET_S(static_cast<std::size_t>(i64_of(item)), setsize, mask);
    int r = sched_setaffinity(pid, setsize, mask);
    int error = errno;
    CPU_FREE(mask);
    errno = error;
    return result(r);
}
Ref p_pidfd_open(Args a) { return result(syscall(SYS_pidfd_open, static_cast<pid_t>(int_of(a.pos(0))), static_cast<unsigned>(i64_of(a.pos(1))))); }
Ref p_ctermid(Args) {                            // os_ctermid_impl
    char buffer[L_ctermid];
    if (ctermid(buffer) == nullptr) return failed();
    return bytes_new(std::string_view(buffer));
}
Ref p_getlogin(Args) {                           // os_getlogin_impl: the name, the error, or None where there is neither
    errno = 0;
    const char* name = getlogin();
    if (name != nullptr) return bytes_new(std::string_view(name));
    return errno != 0 ? failed() : none_ref();
}
Ref p_getgrouplist(Args a) {                     // (user, gid): os_getgrouplist_impl, the list grown as the C library asks
    int ngroups = 1 + NGROUPS_MAX;
    std::vector<gid_t> groups;
    for (;;) {
        try {
            groups.resize(static_cast<std::size_t>(ngroups));
        } catch (const std::bad_alloc&) {
            raise_new("MemoryError", "");
        }
        int before = ngroups;
        if (getgrouplist(text_of(a.pos(0)), static_cast<gid_t>(i64_of(a.pos(1))), groups.data(), &ngroups) != -1) break;
        if (ngroups <= before) {
            if (ngroups > INT_MAX / 2) raise_new("MemoryError", "");
            ngroups *= 2;
        }
    }
    Ref out = list_new({});
    for (int i = 0; i < ngroups; ++i) {
        Ref g = int_from_u64(groups[static_cast<std::size_t>(i)]);
        list_append(out.get(), g.get());
    }
    return out;
}
// ---- several buffers at once, and descriptors with no file (C-7-69)
// readv and preadv: (fd, sizes[, offset]). One call into buffers of the sizes the program's have; the bytes come back whole, for
// the prelude to lay into the program's buffers in the order the kernel filled them
Ref p_readv(Args a) {
    auto& sizes = static_cast<Tuple*>(a.pos(1).object())->items;
    std::vector<std::string> parts(sizes.size());
    std::vector<iovec> iov(sizes.size());
    try {
        for (std::size_t i = 0; i < sizes.size(); ++i) {
            parts[i].resize(static_cast<std::size_t>(i64_of(sizes[i])));
            iov[i] = {parts[i].data(), parts[i].size()};
        }
    } catch (const std::bad_alloc&) {
        raise_new("MemoryError", "");
    }
    ssize_t n = interruptible([&] {
        return a.npos > 2 ? preadv(int_of(a.pos(0)), iov.data(), static_cast<int>(iov.size()), i64_of(a.pos(2))) : readv(int_of(a.pos(0)), iov.data(), static_cast<int>(iov.size()));
    });
    if (n < 0) return failed();
    std::string out;
    out.reserve(static_cast<std::size_t>(n));
    for (std::size_t i = 0; i < parts.size() && out.size() < static_cast<std::size_t>(n); ++i) out.append(parts[i], 0, static_cast<std::size_t>(n) - out.size());
    return bytes_new(out);
}
Ref p_writev(Args a) {                           // (fd, parts[, offset]): writev, pwritev
    auto& parts = static_cast<Tuple*>(a.pos(1).object())->items;
    std::vector<iovec> iov(parts.size());
    for (std::size_t i = 0; i < parts.size(); ++i) {
        const std::string& data = bytes_data(parts[i]);
        iov[i] = {const_cast<char*>(data.data()), data.size()};
    }
    ssize_t n = interruptible([&] {
        return a.npos > 2 ? pwritev(int_of(a.pos(0)), iov.data(), static_cast<int>(iov.size()), i64_of(a.pos(2))) : writev(int_of(a.pos(0)), iov.data(), static_cast<int>(iov.size()));
    });
    return result(n);
}
// eventfd: (b"make", initval, flags), (b"read", fd) -> (value,), (b"write", fd, value as 64 bits read signed)
Ref p_eventfd(Args a) {
    const std::string& which = bytes_data(a.pos(0));
    if (which == "make") return result(eventfd(static_cast<unsigned>(i64_of(a.pos(1))), int_of(a.pos(2))));
    if (which == "write") return result(eventfd_write(int_of(a.pos(1)), static_cast<eventfd_t>(i64_of(a.pos(2)))));
    eventfd_t value = 0;
    if (eventfd_read(int_of(a.pos(1)), &value) != 0) return failed();
    Ref v = int_from_u64(value);
    return tuple_new({v.get()});
}
Ref p_memfd(Args a) { return result(memfd_create(text_of(a.pos(0)), static_cast<unsigned>(i64_of(a.pos(1))))); }   // (name, flags)
Ref p_mknod(Args a) {                            // (path, mode, device or None for a fifo, dir_fd): mknodat, mkfifoat; again after a signal
    int r = interruptible([&] {
        return a.pos(2) == None() ? mkfifoat(dir_fd_of(a, 3), text_of(a.pos(0)), static_cast<mode_t>(int_of(a.pos(1))))
                                  : mknodat(dir_fd_of(a, 3), text_of(a.pos(0)), static_cast<mode_t>(int_of(a.pos(1))), static_cast<dev_t>(i64_of(a.pos(2))));
    });
    return result(r);
}
Ref p_splice(Args a) {                           // (src, dst, count, offset_src or None, offset_dst or None, flags)
    off_t in = 0, out = 0;
    off_t* from = a.pos(3) == None() ? nullptr : &in;
    off_t* to = a.pos(4) == None() ? nullptr : &out;
    if (from != nullptr) in = static_cast<off_t>(i64_of(a.pos(3)));
    if (to != nullptr) out = static_cast<off_t>(i64_of(a.pos(4)));
    ssize_t r = interruptible([&] { return splice(int_of(a.pos(0)), from, int_of(a.pos(1)), to, static_cast<std::size_t>(i64_of(a.pos(2))), static_cast<unsigned>(i64_of(a.pos(5)))); });
    return result(r);
}
// ---- the file system and the configured limits (C-7-68)
Ref p_statvfs(Args a) {                          // (path or fd, again after a signal): _pystatvfs_fromstructstatvfs's eleven
    struct statvfs st;
    int r;
    if (is_int(a.pos(0))) {                      // os_fstatvfs_impl loops; os.statvfs of a descriptor is one call
        r = truth(a.pos(1)) ? interruptible([&] { return fstatvfs(int_of(a.pos(0)), &st); }) : fstatvfs(int_of(a.pos(0)), &st);
    } else {
        r = statvfs(text_of(a.pos(0)), &st);
    }
    if (r != 0) return failed();
    Ref v[11] = {int_from_i64(static_cast<long>(st.f_bsize)), int_from_i64(static_cast<long>(st.f_frsize)), int_from_i64(static_cast<long long>(st.f_blocks)),
                 int_from_i64(static_cast<long long>(st.f_bfree)), int_from_i64(static_cast<long long>(st.f_bavail)), int_from_i64(static_cast<long long>(st.f_files)),
                 int_from_i64(static_cast<long long>(st.f_ffree)), int_from_i64(static_cast<long long>(st.f_favail)), int_from_i64(static_cast<long>(st.f_flag)),
                 int_from_i64(static_cast<long>(st.f_namemax)), int_from_u64(st.f_fsid)};
    return tuple_new({v[0].get(), v[1].get(), v[2].get(), v[3].get(), v[4].get(), v[5].get(), v[6].get(), v[7].get(), v[8].get(), v[9].get(), v[10].get()});
}
// sysconf, pathconf and fpathconf give -1 for "no limit" as well as for an error, so errno travels beside the value: (errno,
// value); confstr gives its text, None for a name with no value, or the error
Ref p_conf(Args a) {                             // (which, name[, path or fd])
    const std::string& which = bytes_data(a.pos(0));
    int name = int_of(a.pos(1));
    errno = 0;
    if (which == "confstr") {
        char small[255];
        std::size_t len = confstr(name, small, sizeof(small));
        if (len == 0) return errno != 0 ? failed() : none_ref();
        if (len < sizeof(small)) return bytes_new(std::string_view(small, len - 1));
        std::string big(len, '\0');
        std::size_t again = confstr(name, big.data(), len);
        return bytes_new(std::string_view(big.data(), again - 1));
    }
    long value = which == "sysconf" ? sysconf(name) : is_int(a.pos(2)) ? fpathconf(int_of(a.pos(2)), name) : pathconf(text_of(a.pos(2)), name);
    Ref e = int_from_i64(value == -1 ? errno : 0), v = int_from_i64(value);
    return tuple_new({e.get(), v.get()});
}
// ---- ownership and ids (C-7-67)
// os_chown_impl, os_fchown_impl, os_lchown_impl: (which, path or fd, uid, gid[, dir_fd, follow_symlinks]); an id is -1 for
// "leave it" or 32 bits
Ref p_chown(Args a) {
    const std::string& which = bytes_data(a.pos(0));
    uid_t uid = static_cast<uid_t>(i64_of(a.pos(2)));
    gid_t gid = static_cast<gid_t>(i64_of(a.pos(3)));
    if (which == "fchown") {
        return result(interruptible([&] { return fchown(int_of(a.pos(1)), uid, gid); }));
    }
    if (which == "lchown") return result(lchown(text_of(a.pos(1)), uid, gid));
    if (is_int(a.pos(1))) return result(fchown(int_of(a.pos(1)), uid, gid));
    int dir_fd = dir_fd_of(a, 4);
    bool follow = truth(a.pos(5));
    if (!follow && dir_fd == AT_FDCWD) return result(lchown(text_of(a.pos(1)), uid, gid));
    if (dir_fd != AT_FDCWD || !follow) return result(fchownat(dir_fd, text_of(a.pos(1)), uid, gid, follow ? 0 : AT_SYMLINK_NOFOLLOW));
    return result(chown(text_of(a.pos(1)), uid, gid));
}
Ref p_ids(Args a) {                              // (which[, ...]): ids come back unsigned, as the kernel has them
    const std::string& which = bytes_data(a.pos(0));
    if (which == "getgroups") {
        int n = getgroups(0, nullptr);
        if (n < 0) return failed();
        std::vector<gid_t> groups(static_cast<std::size_t>(n));
        if (n > 0 && (n = getgroups(n, groups.data())) == -1) return failed();
        Ref out = list_new({});
        for (int i = 0; i < n; ++i) {
            Ref g = int_from_u64(groups[static_cast<std::size_t>(i)]);
            list_append(out.get(), g.get());
        }
        return out;
    }
    if (which == "getpgrp") return int_from_i64(getpgrp());
    if (which == "getpgid") return result(getpgid(int_of(a.pos(1))));
    if (which == "getsid") return result(getsid(int_of(a.pos(1))));
    if (which == "getresuid" || which == "getresgid") {
        unsigned r, e, s;
        static_assert(sizeof(uid_t) == sizeof(unsigned) && sizeof(gid_t) == sizeof(unsigned));
        if ((which == "getresuid" ? getresuid(&r, &e, &s) : getresgid(&r, &e, &s)) < 0) return failed();
        Ref x = int_from_u64(r), y = int_from_u64(e), z = int_from_u64(s);
        return tuple_new({x.get(), y.get(), z.get()});
    }
    // getpriority and nice: any value is a priority, so the error travels beside it: (errno, value)
    errno = 0;
    int value = which == "getpriority" ? getpriority(static_cast<__priority_which_t>(int_of(a.pos(1))), static_cast<id_t>(int_of(a.pos(2)))) : nice(int_of(a.pos(1)));
    int error = which == "getpriority" ? errno : (value == -1 ? errno : 0);
    Ref e = int_from_i64(error), v = int_from_i64(value);
    return tuple_new({e.get(), v.get()});
}
Ref p_loadavg(Args) {                            // os_getloadavg_impl: None when unobtainable
    double v[3];
    if (getloadavg(v, 3) != 3) return none_ref();
    Ref x = float_ref(v[0]), y = float_ref(v[1]), z = float_ref(v[2]);
    return tuple_new({x.get(), y.get(), z.get()});
}
Ref p_sched_yield(Args) { return result(sched_yield()); }
Ref p_getrandom(Args a) {                        // (size, flags): os_getrandom_impl, again after a signal
    std::size_t size = static_cast<std::size_t>(i64_of(a.pos(0)));
    std::unique_ptr<char[]> buf;
    try {
        buf = std::make_unique_for_overwrite<char[]>(size);
    } catch (const std::bad_alloc&) {
        raise_new("MemoryError", "");
    }
    ssize_t n = interruptible([&] { return getrandom(buf.get(), size, static_cast<unsigned>(int_of(a.pos(1)))); });
    if (n < 0) return failed();
    return bytes_new(std::string_view(buf.get(), static_cast<std::size_t>(n)));
}
// ---- descriptors (C-7-65)
// os_dup2_impl on this platform: dup3 with O_CLOEXEC for a descriptor that is not to be inherited (which refuses the same number
// twice), dup2 otherwise
Ref p_dup2(Args a) {                             // (fd, fd2, inheritable)
    int fd = int_of(a.pos(0)), fd2 = int_of(a.pos(1));
    return result(truth(a.pos(2)) ? dup2(fd, fd2) : dup3(fd, fd2, O_CLOEXEC));
}
Ref p_pipe(Args a) {                             // (flags): pipe2; os.pipe asks for O_CLOEXEC
    int fds[2];
    if (pipe2(fds, int_of(a.pos(0))) != 0) return failed();
    return tuple_new({Obj::small(fds[0]), Obj::small(fds[1])});
}
// _Py_get_inheritable, and _Py_set_inheritable by its fcntl path (the ioctl it tries first changes the same flag)
Ref p_inheritable(Args a) {                      // (fd[, inheritable]): 1 or 0, or 0 when set
    int fd = int_of(a.pos(0));
    int flags = fcntl(fd, F_GETFD, 0);
    if (flags < 0) return failed();
    if (a.npos == 1) return int_from_i64((flags & FD_CLOEXEC) != 0 ? 0 : 1);
    int wanted = truth(a.pos(1)) ? (flags & ~FD_CLOEXEC) : (flags | FD_CLOEXEC);
    if (wanted != flags && fcntl(fd, F_SETFD, wanted) < 0) return failed();
    return int_from_i64(0);
}
Ref p_blocking(Args a) {                         // (fd[, blocking]): _Py_get_blocking (F_GETFL), _Py_set_blocking (FIONBIO)
    int fd = int_of(a.pos(0));
    if (a.npos == 1) {
        int flags = fcntl(fd, F_GETFL, 0);
        if (flags < 0) return failed();
        return int_from_i64((flags & O_NONBLOCK) != 0 ? 0 : 1);
    }
    int arg = truth(a.pos(1)) ? 0 : 1;
    return result(ioctl(fd, FIONBIO, &arg));
}
Ref p_closerange(Args a) {                       // (first, last), both closed: _Py_closerange, whose errors are ignored
    int first = std::max(int_of(a.pos(0)), 0), last = int_of(a.pos(1));
    if (close_range(static_cast<unsigned>(first), static_cast<unsigned>(last), 0) != 0)
        for (int i = first; i <= last; i++) (void)close(i);
    return int_from_i64(0);
}
Ref p_fildes(Args a) {                           // (which, fd): posix_fildes_fd, again after a signal
    const std::string& which = bytes_data(a.pos(0));
    int fd = int_of(a.pos(1));
    return result(interruptible([&] { return which == "fchdir" ? fchdir(fd) : which == "fdatasync" ? fdatasync(fd) : fsync(fd); }));
}
Ref p_sync(Args) {
    sync();
    return int_from_i64(0);
}
Ref p_truncate(Args a) {                         // (path or fd, length): os_truncate_impl, os_ftruncate_impl
    if (!is_int(a.pos(0))) return result(truncate(text_of(a.pos(0)), i64_of(a.pos(1))));
    return result(interruptible([&] { return ftruncate(int_of(a.pos(0)), i64_of(a.pos(1))); }));
}
Ref p_pread(Args a) {                            // (fd, length, offset)
    std::size_t length = static_cast<std::size_t>(i64_of(a.pos(1)));
    std::unique_ptr<char[]> buf;
    try {
        buf = std::make_unique_for_overwrite<char[]>(length);
    } catch (const std::bad_alloc&) {
        raise_new("MemoryError", "");
    }
    ssize_t n = interruptible([&] { return pread(int_of(a.pos(0)), buf.get(), length, i64_of(a.pos(2))); });
    if (n < 0) return failed();
    return bytes_new(std::string_view(buf.get(), static_cast<std::size_t>(n)));
}
Ref p_pwrite(Args a) {                           // (fd, data, offset)
    const std::string& data = bytes_data(a.pos(1));
    ssize_t n = interruptible([&] { return pwrite(int_of(a.pos(0)), data.data(), data.size(), i64_of(a.pos(2))); });
    return result(n);
}
Ref p_lockf(Args a) { return result(lockf(int_of(a.pos(0)), int_of(a.pos(1)), i64_of(a.pos(2)))); }   // (fd, command, length)
// posix_fallocate and posix_fadvise give the error as their result, not in errno: (which, fd, offset, length[, advice])
Ref p_posix_f(Args a) {
    int r;
    for (;;) {                                   // os_posix_fallocate_impl: `while (result == EINTR && !(async_err = PyErr_CheckSignals()))`
        r = bytes_data(a.pos(0)) == "fallocate" ? posix_fallocate(int_of(a.pos(1)), i64_of(a.pos(2)), i64_of(a.pos(3)))
                                                : posix_fadvise(int_of(a.pos(1)), i64_of(a.pos(2)), i64_of(a.pos(3)), int_of(a.pos(4)));
        if (r != EINTR) break;
        check_signals();
    }
    return int_from_i64(-r);
}
Ref p_strerror(Args a) { return strerror_text(int_of(a.pos(0))); }
Ref p_decode_locale(Args a) { return decode_locale(bytes_data(a.pos(0)).c_str(), true); }   // a zone's name: PyUnicode_DecodeLocale(..., "surrogateescape")
Ref p_umask(Args a) { return int_from_i64(umask(static_cast<mode_t>(int_of(a.pos(0))))); }
Ref p_urandom(Args a) {
    std::string buf(static_cast<std::size_t>(i64_of(a.pos(0))), '\0');
    std::size_t done = 0;
    while (done < buf.size()) {
        ssize_t n = getrandom(buf.data() + done, buf.size() - done, 0);
        if (n < 0) {
            if (errno == EINTR) {                // py_getrandom with raise: "if (PyErr_CheckSignals()) return -1;" and on
                check_signals();
                continue;
            }
            throw NotImplemented("os.urandom when getrandom fails");
        }
        done += static_cast<std::size_t>(n);
    }
    return bytes_new(buf);
}
Ref p_cpu_count(Args) {                          // os_cpu_count_impl: the configuration's (PYTHON_CPU_COUNT), else the system's
    if (start_up().cpu_count > 0) return int_from_i64(start_up().cpu_count);
    return int_from_i64(sysconf(_SC_NPROCESSORS_ONLN));
}
Ref p_terminal_size(Args a) {
    winsize w{};
    if (ioctl(int_of(a.pos(0)), TIOCGWINSZ, &w) != 0) return failed();
    Ref columns = int_from_i64(w.ws_col), lines = int_from_i64(w.ws_row);
    return tuple_new({columns.get(), lines.get()});
}
Ref p_uname(Args) {
    utsname u{};
    if (uname(&u) != 0) return failed();
    Ref a = bytes_new(u.sysname), b = bytes_new(u.nodename), c = bytes_new(u.release), d = bytes_new(u.version), e = bytes_new(u.machine);
    return tuple_new({a.get(), b.get(), c.get(), d.get(), e.get()});
}
Ref p_times(Args) {
    tms t{};
    clock_t elapsed = times(&t);
    if (elapsed == static_cast<clock_t>(-1)) return failed();
    double ticks = static_cast<double>(sysconf(_SC_CLK_TCK));
    Ref a = float_ref(static_cast<double>(t.tms_utime) / ticks), b = float_ref(static_cast<double>(t.tms_stime) / ticks),
        c = float_ref(static_cast<double>(t.tms_cutime) / ticks), d = float_ref(static_cast<double>(t.tms_cstime) / ticks),
        e = float_ref(static_cast<double>(elapsed) / ticks);
    return tuple_new({a.get(), b.get(), c.get(), d.get(), e.get()});
}
Ref p_getpid(Args) { return int_from_i64(getpid()); }
Ref p_getppid(Args) { return int_from_i64(getppid()); }
// the password and group databases (pwdmodule.c, grpmodule.c): an entry's fields as bytes and ints, None when there is none
Ref passwd_entry(const passwd* p) {
    if (p == nullptr) return none_ref();
    Ref name = bytes_new(p->pw_name), passwd = bytes_new(p->pw_passwd == nullptr ? "" : p->pw_passwd), uid = int_from_u64(p->pw_uid), gid = int_from_u64(p->pw_gid),
        gecos = bytes_new(p->pw_gecos == nullptr ? "" : p->pw_gecos), dir = bytes_new(p->pw_dir == nullptr ? "" : p->pw_dir), shell = bytes_new(p->pw_shell == nullptr ? "" : p->pw_shell);
    return tuple_new({name.get(), passwd.get(), uid.get(), gid.get(), gecos.get(), dir.get(), shell.get()});
}
Ref group_entry(const group* g) {
    if (g == nullptr) return none_ref();
    Ref members = list_new({});
    for (char** m = g->gr_mem; m != nullptr && *m != nullptr; ++m) {
        Ref member = bytes_new(*m);
        list_append(members.get(), member.get());
    }
    Ref name = bytes_new(g->gr_name), passwd = bytes_new(g->gr_passwd == nullptr ? "" : g->gr_passwd), gid = int_from_u64(g->gr_gid);
    return tuple_new({name.get(), passwd.get(), gid.get(), members.get()});
}
Ref p_getpwuid(Args a) { errno = 0; return passwd_entry(getpwuid(static_cast<uid_t>(i64_of(a.pos(0))))); }
Ref p_getpwnam(Args a) { errno = 0; return passwd_entry(getpwnam(bytes_data(a.pos(0)).c_str())); }
Ref p_getpwall(Args) {
    Ref out = list_new({});
    setpwent();
    while (const passwd* p = getpwent()) {
        Ref e = passwd_entry(p);
        list_append(out.get(), e.get());
    }
    endpwent();
    return out;
}
Ref p_getgrgid(Args a) { errno = 0; return group_entry(getgrgid(static_cast<gid_t>(i64_of(a.pos(0))))); }
Ref p_getgrnam(Args a) { errno = 0; return group_entry(getgrnam(bytes_data(a.pos(0)).c_str())); }
Ref p_getgrall(Args) {
    Ref out = list_new({});
    setgrent();
    while (const group* g = getgrent()) {
        Ref e = group_entry(g);
        list_append(out.get(), e.get());
    }
    endgrent();
    return out;
}
// the C library's locale (Modules/_localemodule.c): bytes in; the library's text out as CPython decodes it, None for NULL
const char* c_string_or_null(Obj v) { return v == None() ? nullptr : bytes_data(v).c_str(); }
// PyUnicode_DecodeLocale (Objects/unicodeobject.c, unicode_decode_locale with the current locale; Python/fileutils.c,
// decode_current_locale, _Py_mbstowcs, _Py_mbrtowc, is_valid_wide_char): the text by LC_CTYPE as it stands, in UTF-8 mode
// too. Strict (CPython's errors NULL), a byte that does not decode raises UnicodeDecodeError for the codec "locale"; with
// surrogateescape it becomes U+DC00 + the byte
// (decode_locale and strerror_text are the runtime's, declared in runtime.hpp: every text the C library gives goes through)
bool valid_wide_char(wchar_t ch) { return !(ch >= 0xD800 && ch <= 0xDFFF) && ch <= 0x10FFFF; }
// PyUnicode_FromWideChar: on UCS-4 builds even a lone surrogate is a character. Check the unsigned Py_UCS4 value.
void append_wide(std::u32string& cps, const wchar_t* w, std::size_t n) {
    for (std::size_t i = 0; i < n; ++i) {
        const auto ch = static_cast<char32_t>(w[i]);
        if (ch > 0x10ffff) {
            char message[80];
            std::snprintf(message, sizeof message, "character U+%x is not in range [U+0000; U+10ffff]", static_cast<unsigned>(ch));
            raise_new("ValueError", message);
        }
        cps += ch;
    }
}
Ref str_of_wide(const wchar_t* w, std::size_t n) {
    std::u32string cps;
    cps.reserve(n);
    append_wide(cps, w, n);
    return str_from_codepoints(cps);
}
}  // namespace
Ref decode_locale(const char* arg, bool surrogateescape) {
    const std::size_t failed = static_cast<std::size_t>(-1), incomplete = static_cast<std::size_t>(-2);
    // A count below the capacity means mbstowcs saw the terminator. If it filled the buffer, start over
    // with the C's sizing pass: no assumption about the number of characters per byte in this locale.
    wchar_t local[128];
    std::size_t count = mbstowcs(local, arg, std::size(local));
    if (count < std::size(local) && std::all_of(local, local + count, valid_wide_char))
        return str_of_wide(local, count);
    if (count == std::size(local)) {
        const std::size_t argsize = mbstowcs(nullptr, arg, 0);
        if (argsize != failed) {
            std::vector<wchar_t> whole(argsize + 1);
            count = mbstowcs(whole.data(), arg, whole.size());
            if (count != failed && std::all_of(whole.data(), whole.data() + count, valid_wide_char))
                return str_of_wide(whole.data(), count);
        }
    }
    // the conversion failed: character by character, escaping (or refusing) what does not decode
    std::size_t left = std::strlen(arg) + 1;
    std::vector<wchar_t> res(left);
    const unsigned char* in = reinterpret_cast<const unsigned char*>(arg);
    std::size_t out = 0;
    mbstate_t mbs;
    std::memset(&mbs, 0, sizeof mbs);
    while (left != 0) {
        std::size_t converted = mbrtowc(&res[out], reinterpret_cast<const char*>(in), left, &mbs);
        if (converted != 0 && converted != failed && converted != incomplete && !valid_wide_char(res[out])) converted = failed;
        if (converted == 0) break;               // the end of the string
        if (converted == failed || converted == incomplete) {
            if (!surrogateescape) {
                const auto at = static_cast<std::int64_t>(in - reinterpret_cast<const unsigned char*>(arg));
                Ref codec = str_new("locale"), object = bytes_new(arg), why = str_new("decoding error");
                Ref exc = invoke(Obj::of(exception_class("UnicodeDecodeError")),
                                 {codec.get(), object.get(), Obj::small(at), Obj::small(at + 1), why.get()});
                raise(exc.get());
            }
            res[out++] = static_cast<wchar_t>(0xdc00 + *in++);
            --left;
            std::memset(&mbs, 0, sizeof mbs);
            continue;
        }
        in += converted;
        left -= converted;
        ++out;
    }
    return str_of_wide(res.data(), out);
}
Ref strerror_text(int code) {                    // _Py_strerror: the GNU strerror_r with a buffer of a hundred bytes
    char buffer[100];
    const char* message = strerror_r(code, buffer, sizeof buffer);
    return decode_locale(message, true);
}
namespace {
Ref decoded_or_none(const char* s) { return s == nullptr ? none_ref() : decode_locale(s); }
// LC_CTYPE made the locale of another category while its text is decoded (locale_decode_monetary, _Py_GetLocaleconvNumeric
// and change_locale all do this), and put back when the object goes: also where the decoding raises
struct CtypeAs {
    std::string old;
    bool changed = false;
    CtypeAs(int category, const char* query_error) {
        const char* ctype = setlocale(LC_CTYPE, nullptr);
        if (ctype == nullptr) raise_new(query_error, "failed to get LC_CTYPE locale");
        old = ctype;
        const char* loc = setlocale(category, nullptr);
        if (loc != nullptr && old != loc) {
            setlocale(LC_CTYPE, loc);
            changed = true;
        }
    }
    CtypeAs(const CtypeAs&) = delete;
    CtypeAs& operator=(const CtypeAs&) = delete;
    ~CtypeAs() {
        if (changed) setlocale(LC_CTYPE, old.c_str());
    }
};
Ref p_setlocale(Args a) { return decoded_or_none(setlocale(int_of(a.pos(0)), c_string_or_null(a.pos(1)))); }
Ref grouping_list(const char* s) {               // copy_grouping: the bytes up to a 0, CHAR_MAX included when it ends the run
    Ref out = list_new({});
    if (s == nullptr || s[0] == '\0') return out;
    for (std::size_t i = 0;; ++i) {
        Ref v = int_from_i64(static_cast<signed char>(s[i]));
        list_append(out.get(), v.get());
        if (s[i] == 0 || s[i] == CHAR_MAX) break;
    }
    return out;
}
bool one_ascii(const char* s) { return std::strlen(s) == 1 && static_cast<unsigned char>(s[0]) <= 127; }   // locale_is_ascii
bool short_ascii(const char* s) { return !(std::strlen(s) > 1 || static_cast<unsigned char>(s[0]) > 127); }
Ref p_localeconv(Args) {                         // (name, value) pairs in the order the C module builds its dict
    lconv* l = localeconv();
    Ref out = list_new({});
    auto text = [&](const char* name, const char* value) {
        Ref n = str_new(name), v = decode_locale(value), pair = tuple_new({n.get(), v.get()});
        list_append(out.get(), pair.get());
    };
    auto number = [&](const char* name, char value) {
        Ref n = str_new(name), v = int_from_i64(static_cast<signed char>(value)), pair = tuple_new({n.get(), v.get()});
        list_append(out.get(), pair.get());
    };
    auto grouping = [&](const char* name, const char* value) {
        Ref n = str_new(name), v = grouping_list(value), pair = tuple_new({n.get(), v.get()});
        list_append(out.get(), pair.get());
    };
    {                                            // locale_decode_monetary: the four in LC_MONETARY's encoding, where one is
        std::unique_ptr<CtypeAs> monetary;       // not a single ASCII character
        if (!one_ascii(l->int_curr_symbol) || !one_ascii(l->currency_symbol) || !one_ascii(l->mon_decimal_point)
            || !one_ascii(l->mon_thousands_sep))
            monetary = std::make_unique<CtypeAs>(LC_MONETARY, "RuntimeWarning");
        text("int_curr_symbol", l->int_curr_symbol);
        text("currency_symbol", l->currency_symbol);
        text("mon_decimal_point", l->mon_decimal_point);
        text("mon_thousands_sep", l->mon_thousands_sep);
    }
    grouping("mon_grouping", l->mon_grouping);
    text("positive_sign", l->positive_sign);
    text("negative_sign", l->negative_sign);
    number("int_frac_digits", l->int_frac_digits);
    number("frac_digits", l->frac_digits);
    number("p_cs_precedes", l->p_cs_precedes);
    number("p_sep_by_space", l->p_sep_by_space);
    number("n_cs_precedes", l->n_cs_precedes);
    number("n_sep_by_space", l->n_sep_by_space);
    number("p_sign_posn", l->p_sign_posn);
    number("n_sign_posn", l->n_sign_posn);
    {                                            // _Py_GetLocaleconvNumeric: the two in LC_NUMERIC's encoding, where one is
        std::unique_ptr<CtypeAs> numeric;        // longer than a byte or outside ASCII; both decoded before either is stored
        if (!short_ascii(l->decimal_point) || !short_ascii(l->thousands_sep)) numeric = std::make_unique<CtypeAs>(LC_NUMERIC, "RuntimeWarning");
        Ref point = decode_locale(l->decimal_point), sep = decode_locale(l->thousands_sep);
        Ref n1 = str_new("decimal_point"), p1 = tuple_new({n1.get(), point.get()});
        list_append(out.get(), p1.get());
        Ref n2 = str_new("thousands_sep"), p2 = tuple_new({n2.get(), sep.get()});
        list_append(out.get(), p2.get());
    }
    grouping("grouping", l->grouping);
    return out;
}
std::wstring wide_of(Obj v) {                    // PyUnicode_AsWideCharString: the code points, wchar_t being UCS-4 here
    const Str* s = as_str(v);
    std::wstring out;
    for (std::size_t i = 0; i < s->length; ++i) out += static_cast<wchar_t>(s->at(i));
    return out;
}
Ref p_strcoll(Args a) { return int_from_i64(wcscoll(wide_of(a.pos(0)).c_str(), wide_of(a.pos(1)).c_str())); }
Ref p_strxfrm(Args a) {
    std::wstring s = wide_of(a.pos(0));
    std::size_t n = wcsxfrm(nullptr, s.c_str(), 0);
    std::wstring out(n + 1, L'\0');
    wcsxfrm(out.data(), s.c_str(), n + 1);
    std::u32string cps;
    for (std::size_t i = 0; i < n; ++i) cps += static_cast<char32_t>(out[i]);
    return str_from_codepoints(cps);
}
// _locale_nl_langinfo_impl for an item the prelude has checked: (item, the item's category). The text is taken first; where
// the category is not LC_CTYPE and the text is not all ASCII (always for ALT_DIGITS and ERA with any text: gh-133740),
// LC_CTYPE is the category's locale while it is decoded. glibc separates the strings of ALT_DIGITS (at most 100) and ERA
// with NULs, which become semicolons (decode_strings)
Ref p_nl_langinfo(Args a) {
    const int item = int_of(a.pos(0)), category = int_of(a.pos(1));
    const char* result = nl_langinfo(static_cast<nl_item>(item));
    if (result == nullptr) result = "";
    const bool strings = item == ALT_DIGITS || item == ERA;
    const bool ascii = std::all_of(result, result + std::strlen(result), [](char c) { return static_cast<unsigned char>(c) <= 127; });
    std::unique_ptr<CtypeAs> other;
    if (category != LC_CTYPE && *result != '\0' && (strings || !ascii)) other = std::make_unique<CtypeAs>(category, "RuntimeError");
    if (strings && *result != '\0') {
        const std::size_t max_count = item == ALT_DIGITS ? 100 : static_cast<std::size_t>(-1);
        std::string joined;
        std::size_t i = 0;
        for (std::size_t count = 0; count < max_count && result[i] != '\0'; ++count) {
            const std::size_t n = std::strlen(result + i);
            if (count != 0) joined += ';';
            joined.append(result + i, n);
            i += n + 1;
        }
        return decode_locale(joined.c_str());
    }
    return decode_locale(result);
}
Ref p_getencoding(Args) {                        // _Py_GetLocaleEncoding: the codeset's name, "utf-8" for none
    const char* encoding = nl_langinfo(CODESET);
    if (encoding == nullptr || encoding[0] == '\0') return str_new("utf-8");
    return decode_locale(encoding, true);
}
Ref p_gettext(Args a) {                          // (domain or None, msg, category or None): gettext, dgettext, dcgettext
    const char* msg = bytes_data(a.pos(1)).c_str();
    const char* domain = c_string_or_null(a.pos(0));
    if (a.pos(2) != None()) return decode_locale(dcgettext(domain, msg, int_of(a.pos(2))));
    return decode_locale(domain == nullptr ? gettext(msg) : dgettext(domain, msg));
}
Ref p_textdomain(Args a) {                       // NULL: the errno, negative, for the caller's OSError
    const char* domain = textdomain(c_string_or_null(a.pos(0)));
    return domain == nullptr ? failed() : decode_locale(domain);
}
Ref p_bindtextdomain(Args a) {
    const char* dirname = bindtextdomain(bytes_data(a.pos(0)).c_str(), c_string_or_null(a.pos(1)));
    return dirname == nullptr ? failed() : decode_locale(dirname);
}
Ref p_bind_textdomain_codeset(Args a) { return decoded_or_none(bind_textdomain_codeset(bytes_data(a.pos(0)).c_str(), c_string_or_null(a.pos(1)))); }
Ref p_getuid(Args) { return int_from_u64(getuid()); }
Ref p_geteuid(Args) { return int_from_u64(geteuid()); }
Ref p_getgid(Args) { return int_from_u64(getgid()); }
Ref p_getegid(Args) { return int_from_u64(getegid()); }
Ref p_putenv(Args a) { return result(setenv(text_of(a.pos(0)), text_of(a.pos(1)), 1)); }
Ref p_unsetenv(Args a) { return result(unsetenv(text_of(a.pos(0)))); }
Ref p_clearenv(Args) { return result(clearenv()); }
Ref p_exit(Args a) { _exit(int_of(a.pos(0))); }
Ref p_environ(Args) {                            // convertenviron: of a name given twice, the first stands
    Ref d = dict_new();
    auto* dict = static_cast<Dict*>(d.get().object());
    for (char** e = environ; e != nullptr && *e != nullptr; ++e) {
        std::string_view entry(*e);
        std::size_t eq = entry.find('=');
        if (eq == std::string_view::npos) continue;
        Ref k = bytes_new(entry.substr(0, eq)), v = bytes_new(entry.substr(eq + 1));
        if (dict_get(dict, k.get()).is_unset()) dict_set(dict, k.get(), v.get());
    }
    return d;
}
Ref p_refuse(Args a) { throw NotImplemented(name_arg(a.pos(0))->text + " (CPython has it; the runtime does not yet)"); }

// ---- time (Modules/timemodule.c, Python/pytime.c): one C library call each --------------------------------------------------
Ref timespec_pair(const timespec& ts) {
    Ref sec = int_from_i64(static_cast<std::int64_t>(ts.tv_sec)), nsec = int_from_i64(static_cast<std::int64_t>(ts.tv_nsec));
    return tuple_new({sec.get(), nsec.get()});
}
Ref p_clock_gettime(Args a) {                    // (clk_id) -> (sec, nsec), or -errno
    timespec ts{};
    if (clock_gettime(static_cast<clockid_t>(int_of(a.pos(0))), &ts) != 0) return failed();
    return timespec_pair(ts);
}
Ref p_clock_getres(Args a) {
    timespec ts{};
    if (clock_getres(static_cast<clockid_t>(int_of(a.pos(0))), &ts) != 0) return failed();
    return timespec_pair(ts);
}
Ref p_clock_settime(Args a) {                    // (clk_id, sec, nsec)
    timespec ts{};
    ts.tv_sec = static_cast<time_t>(i64_of(a.pos(1)));
    ts.tv_nsec = static_cast<long>(i64_of(a.pos(2)));
    return result(clock_settime(static_cast<clockid_t>(int_of(a.pos(0))), &ts));
}
Ref tm_tuple(const tm& b) {                      // the eleven of tmtotuple, in C's own ranges: tm_year since 1900, tm_mon from 0...
    Ref year = int_from_i64(b.tm_year), mon = int_from_i64(b.tm_mon), mday = int_from_i64(b.tm_mday), hour = int_from_i64(b.tm_hour),
        min = int_from_i64(b.tm_min), sec = int_from_i64(b.tm_sec), wday = int_from_i64(b.tm_wday), yday = int_from_i64(b.tm_yday),
        isdst = int_from_i64(b.tm_isdst), zone = b.tm_zone == nullptr ? none_ref() : bytes_new(b.tm_zone), gmtoff = int_from_i64(b.tm_gmtoff);
    return tuple_new({year.get(), mon.get(), mday.get(), hour.get(), min.get(), sec.get(), wday.get(), yday.get(), isdst.get(), zone.get(), gmtoff.get()});
}
Ref p_localtime(Args a) {                        // _PyTime_localtime: the tm, or -errno (EINVAL when the library says nothing)
    time_t t = static_cast<time_t>(i64_of(a.pos(0)));
    tm b{};
    errno = 0;
    if (localtime_r(&t, &b) == nullptr) { if (errno == 0) errno = EINVAL; return failed(); }
    return tm_tuple(b);
}
Ref p_gmtime(Args a) {                           // _PyTime_gmtime
    time_t t = static_cast<time_t>(i64_of(a.pos(0)));
    tm b{};
    errno = 0;                                   // time_gmtime clears it before calling _PyTime_gmtime
    if (gmtime_r(&t, &b) == nullptr) { if (errno == 0) errno = EINVAL; return failed(); }
    return tm_tuple(b);
}
tm tm_of(Args a, std::size_t at) {               // nine C-range fields, then the zone (bytes or None) and gmtoff (int or None)
    tm b{};
    b.tm_year = int_of(a.pos(at)); b.tm_mon = int_of(a.pos(at + 1)); b.tm_mday = int_of(a.pos(at + 2)); b.tm_hour = int_of(a.pos(at + 3));
    b.tm_min = int_of(a.pos(at + 4)); b.tm_sec = int_of(a.pos(at + 5)); b.tm_wday = int_of(a.pos(at + 6)); b.tm_yday = int_of(a.pos(at + 7));
    b.tm_isdst = int_of(a.pos(at + 8));
    return b;
}
Ref p_mktime(Args a) {                           // time_mktime's sentinel: tm_wday stays -1 only when mktime failed
    tm b = tm_of(a, 0);
    std::string zone;
    if (a.pos(9) != None()) { zone = bytes_data(a.pos(9)); b.tm_zone = zone.c_str(); }
    if (a.pos(10) != None()) b.tm_gmtoff = static_cast<long>(i64_of(a.pos(10)));
    b.tm_wday = -1;
    time_t tt = mktime(&b);
    if (tt == static_cast<time_t>(-1) && b.tm_wday == -1) return none_ref();
    return int_from_i64(static_cast<std::int64_t>(tt));
}
Ref p_strftime(Args a) {                         // time_strftime and time_strftime1 (Modules/timemodule.c)
    const Str* text = name_arg(a.pos(0));
    tm b = tm_of(a, 1);
    if (a.pos(10) != None()) b.tm_zone = bytes_data(a.pos(10)).c_str();
    if (a.pos(11) != None()) b.tm_gmtoff = static_cast<long>(i64_of(a.pos(11)));
    constexpr auto limit = static_cast<std::size_t>(SSIZE_MAX) / sizeof(wchar_t);
    if (text->length > limit - 1) raise_new("MemoryError", "");
    std::wstring format;
    std::u32string result;
    std::size_t bufsize = 1024;
    std::vector<wchar_t> out;
    std::size_t i = 0;
    while (i < text->length) {
        format.clear();
        for (; i < text->length; ++i) {
            char32_t ch = text->at(i);
            if (!ch || ch > 127) break;
            format += static_cast<wchar_t>(ch);
        }
        if (!format.empty()) {
            // A zero can mean empty. The growth limit uses this span's length, but even a zero keeps the new size.
            for (;;) {
                if (bufsize > limit) raise_new("MemoryError", "");
                out.resize(bufsize);
                std::size_t n = wcsftime(out.data(), bufsize, format.c_str(), &b);
                if (n == 0 && bufsize < 256 * format.size()) { bufsize += bufsize; continue; }
                append_wide(result, out.data(), n);
                break;
            }
        }
        while (i < text->length && text->at(i) != '%') result += text->at(i++);
    }
    return str_from_codepoints(result);
}
Ref p_tzset(Args a) {                            // time_tzset imports first. A failed import must leave the C zone alone.
    Ref module = truth(a.pos(0)) ? native_import("time") : none_ref();
    tzset();
    return module;
}
Ref p_timezone_dict(Args a) {                    // PyModule_AddObjectRef checks at the first insertion and writes the dict directly
    if (!is_kind(a.pos(0), Kind::Module)) raise_new("TypeError", "PyModule_AddObjectRef() first argument must be a module");
    return module_dict_get(a.pos(0));
}
Ref p_nanosleep(Args a) {                        // pysleep: clock_nanosleep on the monotonic clock to a deadline, again after a signal
    std::int64_t ns = i64_of(a.pos(0));
    timespec now{};
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return failed();
    timespec deadline{};
    deadline.tv_sec = now.tv_sec + static_cast<time_t>(ns / 1000000000);
    deadline.tv_nsec = now.tv_nsec + static_cast<long>(ns % 1000000000);
    if (deadline.tv_nsec >= 1000000000) { deadline.tv_sec += 1; deadline.tv_nsec -= 1000000000; }
    while (true) {
        int err = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, nullptr);
        if (err == 0) return none_ref();
        if (err != EINTR) { errno = err; return failed(); }
        check_signals();                         // "sleep was interrupted by SIGINT": the handlers, and on to the same deadline
    }
}
Ref p_pthread_getcpuclockid(Args a) {
    clockid_t clk{};
    int err = pthread_getcpuclockid(static_cast<pthread_t>(static_cast<std::uint64_t>(i64_of(a.pos(0)))), &clk);
    if (err != 0) { errno = err; return failed(); }
    Ref id = int_from_i64(clk);
    return tuple_new({id.get()});
}

using Primitive = Ref (*)(Args);
const std::map<std::string_view, Primitive>& primitives() {
    static const std::map<std::string_view, Primitive> table{
        {"stat", p_stat}, {"fstat", p_fstat}, {"getcwd", p_getcwd}, {"listdir", p_listdir}, {"opendir", p_opendir}, {"readdir", p_readdir}, {"closedir", p_closedir}, {"dup", p_dup}, {"rmdir", p_rmdir}, {"unlink", p_unlink}, {"mkdir", p_mkdir},
        {"rename", p_rename}, {"chdir", p_chdir}, {"access", p_access}, {"readlink", p_readlink}, {"symlink", p_symlink}, {"link", p_link},
        {"open", p_open}, {"close", p_close}, {"copy_file_range", p_copy_file_range}, {"readv", p_readv}, {"writev", p_writev}, {"eventfd", p_eventfd}, {"memfd", p_memfd}, {"mknod", p_mknod}, {"splice", p_splice}, {"timerfd", p_timerfd}, {"setid", p_setid}, {"tty", p_tty}, {"spawn", p_spawn}, {"wait", p_wait}, {"system", p_system}, {"kill", p_kill}, {"killpg", p_killpg}, {"check", p_check}, {"look", p_look}, {"look_lean", p_look_lean}, {"exec", p_exec}, {"abort", p_abort}, {"chroot", p_chroot}, {"sched", p_sched}, {"pidfd_open", p_pidfd_open}, {"ctermid", p_ctermid}, {"getlogin", p_getlogin}, {"getgrouplist", p_getgrouplist}, {"sendfile", p_sendfile}, {"chmod", p_chmod}, {"fchmod", p_fchmod}, {"utime", p_utime}, {"xattr", p_xattr}, {"read", p_read}, {"write", p_write}, {"lseek", p_lseek}, {"isatty", p_isatty}, {"statvfs", p_statvfs}, {"conf", p_conf}, {"chown", p_chown}, {"ids", p_ids}, {"loadavg", p_loadavg}, {"sched_yield", p_sched_yield}, {"getrandom", p_getrandom}, {"wstatus", p_wstatus}, {"dev", p_dev}, {"dup2", p_dup2}, {"pipe", p_pipe}, {"inheritable", p_inheritable}, {"blocking", p_blocking}, {"closerange", p_closerange}, {"fildes", p_fildes}, {"sync", p_sync},
        {"truncate", p_truncate}, {"pread", p_pread}, {"pwrite", p_pwrite}, {"lockf", p_lockf}, {"posix_f", p_posix_f}, {"ftruncate", p_ftruncate},
        {"strerror", p_strerror}, {"decode_locale", p_decode_locale}, {"umask", p_umask}, {"urandom", p_urandom}, {"cpu_count", p_cpu_count}, {"terminal_size", p_terminal_size},
        {"uname", p_uname}, {"times", p_times}, {"getpid", p_getpid}, {"getppid", p_getppid}, {"getuid", p_getuid}, {"geteuid", p_geteuid},
        {"getgid", p_getgid}, {"getegid", p_getegid}, {"putenv", p_putenv}, {"unsetenv", p_unsetenv}, {"clearenv", p_clearenv}, {"exit", p_exit},
        {"environ", p_environ}, {"refuse", p_refuse}, {"getpwuid", p_getpwuid}, {"getpwnam", p_getpwnam}, {"getpwall", p_getpwall},
        {"getgrgid", p_getgrgid}, {"getgrnam", p_getgrnam}, {"getgrall", p_getgrall}, {"setlocale", p_setlocale}, {"localeconv", p_localeconv},
        {"strcoll", p_strcoll}, {"strxfrm", p_strxfrm}, {"nl_langinfo", p_nl_langinfo}, {"getencoding", p_getencoding}, {"gettext", p_gettext}, {"textdomain", p_textdomain},
        {"bindtextdomain", p_bindtextdomain}, {"bind_textdomain_codeset", p_bind_textdomain_codeset},
        {"clock_gettime", p_clock_gettime}, {"clock_getres", p_clock_getres}, {"clock_settime", p_clock_settime}, {"localtime", p_localtime},
        {"gmtime", p_gmtime}, {"mktime", p_mktime}, {"strftime", p_strftime}, {"tzset", p_tzset}, {"timezone_dict", p_timezone_dict}, {"nanosleep", p_nanosleep},
        {"pthread_getcpuclockid", p_pthread_getcpuclockid}};
    return table;
}
}  // namespace

Ref i_posix_sys(Obj, Args a) {                   // _sys(name, ...)
    return primitives().at(name_arg(a.pos(0))->text)(Args{a.data + 1, a.npos - 1, nullptr, 0});
}
// _Py_SetLocaleFromEnv(LC_CTYPE), then _Py_CoerceLegacyLocale (PEP 538): the C locale becomes the first of C.UTF-8, C.utf8 and
// UTF-8 the library has, and LC_CTYPE in the environment says so; PYTHONCOERCECLOCALE=0 leaves it
void set_locale_from_environment() {
    const char* set = setlocale(LC_CTYPE, "");
    if (const char* opt = std::getenv("PYTHONCOERCECLOCALE"); opt != nullptr && std::string_view(opt) == "0") return;
    if (const char* all = std::getenv("LC_ALL"); all != nullptr && *all != '\0') return;   // _Py_LegacyLocaleDetected: LC_ALL set is not coerced (A13 #4)
    if (set == nullptr || (std::string_view(set) != "C" && std::string_view(set) != "POSIX")) return;
    for (const char* target : {"C.UTF-8", "C.utf8", "UTF-8"})
        if (setlocale(LC_CTYPE, target) != nullptr) {
            setenv("LC_CTYPE", target, 1);
            return;
        }
}
}  // namespace bella
