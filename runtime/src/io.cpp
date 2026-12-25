// _io's base classes in C++ (D15 (b), the author's B, 2026-12-07): Modules/_io/iobase.c's _IOBase and _RawIOBase, textio.c's
// _TextIOBase and bufferedio.c's _BufferedIOBase, transcribed. An object of any of them, and of any class that derives from
// them (the io classes the prelude still writes in Python, the standard library's, the program's), is of the kind IOBase: the
// header's extensible path keeps its dict and weak references, its own as a subclass's (iobase's struct: dict, weakreflist).
// The methods ask the object for what they need by name, as the C does: `closed`, `readline`, `read`, `write`, `flush`.
#include <cerrno>
#include <cstring>
#include <memory>
#include <optional>
#include <string>
#include <unordered_set>

#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

#include "bella/runtime.hpp"

namespace bella {
std::size_t own_size(Obj v);                     // runtime/src/sizes.cpp
Ref buffered_iternext(Obj self);
namespace {

constexpr std::int64_t DEFAULT_BUFFER_SIZE = 128 * 1024;   // _iomodule.h

Ref& unsupported_class() {                       // the module state's unsupported_operation: the prelude's class, handed in
    static Ref c;
    return c;
}

[[noreturn]] void unsupported(const char* message) {   // iobase_unsupported: PyErr_SetString(state->unsupported_operation, ...)
    if (unsupported_class().get().is_unset()) throw NotImplemented("_io's UnsupportedOperation before the _io prelude has run");
    Ref text = str_new(message);
    Ref exc = invoke(unsupported_class().get(), {text.get()});
    raise(exc.get());
}
[[noreturn]] void raise_bare(const char* type) {      // PyErr_SetNone
    Ref exc = invoke(Obj::of(exception_class(type)), {});
    raise(exc.get());
}
Ref call_method(Obj self, const Str* name, std::initializer_list<Obj> args = {}) {   // PyObject_CallMethod: looked up each time
    Ref method = getattr(self, name);
    return invoke(method.get(), args);
}
std::string tp_name_200(Obj v) {                 // %.200s of Py_TYPE(v)->tp_name
    return name_cut(type_of(v)->name, 200);
}
bool is_bytes(Obj v) { return is_kind(v, Kind::Bytes); }   // PyBytes_Check: bytes or a subclass's instance
const std::string& octets(Obj v) { return static_cast<BytesObject*>(v.object())->data; }
std::string cut_utf8(const std::string& s, std::size_t limit);   // "%.{limit}s" of a C string (below)

// _PyIO_trap_eintr, for an error the caller caught: an OSError whose errno field, read as PyLong_AsLongAndOverflow reads it
// (an int, or __index__'s; past a C long its -1) and kept in a C int (its low 32 bits, RL-1152), is EINTR (the caller goes
// round again); anything else goes on as it was
bool trap_eintr(const PyError& e) {
    if (!isinstance(e.exc.get(), exception_class("OSError"))) return false;
    Obj code = exception_field(e.exc.get(), "errno");
    if (code.is_unset() || code == None()) return false;
    try {
        Ref i = is_int(code) ? Ref::share(code) : int_index_of(code);
        std::int64_t value = 0;
        if (!int_fits_i64(i.get(), value)) return false;
        return static_cast<std::int32_t>(value) == EINTR;   // `int myerrno = PyLong_AsLongAndOverflow(...)`
    } catch (const PyError&) {
        return false;
    }
}

// iobase_is_closed: PyObject_HasAttrWithError(self, "__IOBase_closed"), the state iobase keeps in the object's dict
bool is_closed(Obj self) {
    Ref v = optional_getattr(self, BELLA_NAME("__IOBase_closed"));
    return !v.get().is_unset();
}
// iobase_check_closed: the derived attribute `closed`, which a subclass may define (it is not __IOBase_closed in most cases)
void check_closed(Obj self) {
    Ref res = optional_getattr(self, BELLA_NAME("closed"));
    if (res.get().is_unset()) return;
    bool closed = truth(res.get());
    res = Ref{};
    if (closed) raise_new("ValueError", "I/O operation on closed file.");
}
// _PyIOBase_check_seekable and the others: the object's own answer, which must be True
Ref check_ability(Obj self, const Str* method, const char* message) {
    Ref res = call_method(self, method);
    if (res.get() != boolean(true)) {
        res = Ref{};
        unsupported(message);
    }
    return res;
}

// _Py_convert_optional_to_ssize_t: None, or an integer by __index__ (OverflowError past a Py_ssize_t)
std::int64_t optional_ssize(Obj v, std::int64_t none_value) {
    if (v == None()) return none_value;
    if (is_int(v) || !type_lookup(type_of(v), BELLA_NAME("__index__")).is_unset()) return index_value(v, "OverflowError");   // _PyIndex_Check
    raise_new("TypeError", "argument should be integer or None, not '" + tp_name_200(v) + "'");
}

// A method with `cls: defining_class` and positional-only parameters: the clinic's _PyArg_UnpackKeywords, whose fast path takes
// the arguments as they are; anything else goes to the parser for its error
void defining_class_args(Args a, const char* fname, std::initializer_list<const char*> names, int minpos, int maxpos) {
    if (a.nkw == 0 && static_cast<int>(a.npos) >= minpos && static_cast<int>(a.npos) <= maxpos) return;
    clinic_unpack(fname, names, static_cast<int>(names.size()), minpos, maxpos, a);
}
void no_arguments(Args a, const char* fname) {   // a `cls: defining_class` method with no parameters
    if (a.npos != 0 || a.nkw != 0) raise_new("TypeError", std::string(fname) + "() takes no arguments");
}

// ---- _IOBase ----

Ref io_seek(Obj, Args a) {
    defining_class_args(a, "seek", {"", ""}, 1, 2);
    c_int_arg(a.pos(0));
    if (a.npos > 1) c_int_arg(a.pos(1));
    unsupported("seek");
}
Ref io_tell(Obj self, Args a) {
    noargs(a, "_IOBase.tell");
    return call_method(self, BELLA_NAME("seek"), {Obj::small(0), Obj::small(1)});
}
Ref io_truncate(Obj, Args a) {
    defining_class_args(a, "truncate", {""}, 0, 1);
    unsupported("truncate");
}
Ref io_flush(Obj self, Args a) {
    noargs(a, "_IOBase.flush");
    if (is_closed(self)) raise_new("ValueError", "I/O operation on closed file.");
    return none_ref();
}
Ref io_closed_get(Obj self) { return Ref::steal(boolean(is_closed(self))); }
Ref io_check_closed(Obj self, Args a) {
    noargs(a, "_IOBase._checkClosed");
    check_closed(self);
    return none_ref();
}
Ref io_check_seekable(Obj self, Args a) {
    noargs(a, "_IOBase._checkSeekable");
    return check_ability(self, BELLA_NAME("seekable"), "File or stream is not seekable.");
}
Ref io_check_readable(Obj self, Args a) {
    noargs(a, "_IOBase._checkReadable");
    return check_ability(self, BELLA_NAME("readable"), "File or stream is not readable.");
}
Ref io_check_writable(Obj self, Args a) {
    noargs(a, "_IOBase._checkWritable");
    return check_ability(self, BELLA_NAME("writable"), "File or stream is not writable.");
}
// close: the flush's error is taken off the thread, the flag is stored, and the two errors are chained after
// (_PyErr_ChainExceptions1): a setter of the program's runs with no handler open (RL-850)
Ref io_close(Obj self, Args a) {
    noargs(a, "_IOBase.close");
    if (is_closed(self)) return none_ref();
    std::optional<PyError> failed, second;
    try {
        Ref done = call_method(self, BELLA_NAME("flush"));
    } catch (const PyError& e) {
        failed.emplace(e);
    }
    try {
        setattr(self, BELLA_NAME("__IOBase_closed"), boolean(true));
    } catch (const PyError& e) {
        second.emplace(e);
    }
    if (second) {
        if (failed) set_exception_field(second->exc.get(), "__context__", failed->exc.get());
        reraise_as_is(second->exc.get());
    }
    if (failed) reraise_as_is(failed->exc.get());
    return none_ref();
}
// iobase_finalize, the type's tp_finalize, as the slot wrapper __del__: `closed` asked (anything wrong with it: nothing more),
// `_finalizing` set, close() called, and an error of close reported as unraisable
Ref io_del(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __del__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    int closed = -1;
    try {
        Ref res = optional_getattr(self, BELLA_NAME("closed"));
        if (!res.get().is_unset()) closed = truth(res.get()) ? 1 : 0;
    } catch (const PyError&) {
        closed = -1;
    }
    if (closed == 0) {
        try {
            setattr(self, BELLA_NAME("_finalizing"), boolean(true));
        } catch (const PyError&) {
        }
        std::optional<PyError> failed;
        try {
            Ref done = call_method(self, BELLA_NAME("close"));
        } catch (const PyError& e) {
            failed.emplace(e);
        }
        // PyErr_FormatUnraisable has taken the pending error: the repr and the hook run with whatever was handled around the
        // finaliser, not this error (RL-728)
        if (failed) report_unraisable("Exception ignored while finalizing file ", self, *failed);
    }
    return none_ref();
}
Ref io_seekable(Obj, Args a) {
    noargs(a, "_IOBase.seekable");
    return Ref::steal(boolean(false));
}
Ref io_readable(Obj, Args a) {
    noargs(a, "_IOBase.readable");
    return Ref::steal(boolean(false));
}
Ref io_writable(Obj, Args a) {
    noargs(a, "_IOBase.writable");
    return Ref::steal(boolean(false));
}
Ref io_enter(Obj self, Args a) {
    noargs(a, "_IOBase.__enter__");
    check_closed(self);
    return Ref::share(self);
}
Ref io_exit(Obj self, Args a) {                  // METH_VARARGS: any positional arguments
    if (a.nkw != 0) raise_new("TypeError", "_IOBase.__exit__() takes no keyword arguments");
    return call_method(self, BELLA_NAME("close"));
}
Ref io_fileno(Obj, Args a) {
    no_arguments(a, "fileno");
    unsupported("fileno");
}
Ref io_isatty(Obj self, Args a) {
    noargs(a, "_IOBase.isatty");
    check_closed(self);
    return Ref::steal(boolean(false));
}
// _io__IOBase_readline_impl: a slowish readline, one chunk at a time, by peek() when the object has one
Ref io_readline(Obj self, Args a) {
    clinic(a, "readline", "_IOBase.readline", 0, 1);
    std::int64_t limit = a.npos > 0 ? optional_ssize(a.pos(0), -1) : -1;
    Ref peek = optional_getattr(self, BELLA_NAME("peek"));
    std::string buffer;
    while (limit < 0 || static_cast<std::int64_t>(buffer.size()) < limit) {
        std::int64_t nreadahead = 1;
        if (!peek.get().is_unset()) {
            Ref readahead;
            try {
                readahead = invoke(peek.get(), {Obj::small(1)});
            } catch (const PyError& e) {
                if (trap_eintr(e)) continue;
                rethrow(e);
            }
            if (!is_bytes(readahead.get()))
                raise_new("OSError", "peek() should have returned a bytes object, not '" + tp_name_200(readahead.get()) + "'");
            const std::string& ahead = octets(readahead.get());
            if (!ahead.empty()) {
                std::int64_t n = 0, size = static_cast<std::int64_t>(ahead.size());
                std::int64_t remaining = limit >= 0 ? limit - static_cast<std::int64_t>(buffer.size()) : size;
                while (n < size && n < remaining)
                    if (ahead[static_cast<std::size_t>(n++)] == '\n') break;
                nreadahead = n;
            }
        }
        Ref b;
        try {
            b = call_method(self, BELLA_NAME("read"), {Obj::small(nreadahead)});
        } catch (const PyError& e) {
            if (trap_eintr(e)) continue;
            rethrow(e);
        }
        if (!is_bytes(b.get())) raise_new("OSError", "read() should have returned a bytes object, not '" + tp_name_200(b.get()) + "'");
        if (octets(b.get()).empty()) break;
        buffer += octets(b.get());
        b = Ref{};
        if (buffer.back() == '\n') break;
    }
    Ref result = bytes_new(buffer);
    peek = Ref{};
    return result;
}
Ref io_iter_slot(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __iter__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    return iobase_iter(self);
}
Ref io_next_slot(Obj self, Args a) {             // wrap_next: StopIteration at an end with nothing raised
    if (a.nkw != 0) raise_new("TypeError", "wrapper __next__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    Ref v = iobase_iternext(self);
    if (!is_end(v)) return v;
    Ref exc = invoke(Obj::of(exception_class("StopIteration")), {});
    raise(exc.get());
}
Ref io_readlines(Obj self, Args a) {
    clinic(a, "readlines", "_IOBase.readlines", 0, 1);
    std::int64_t hint = a.npos > 0 ? optional_ssize(a.pos(0), -1) : -1;
    Ref result = list_new({});
    if (hint <= 0) {                             // PyObject_CallMethodObjArgs(result, "extend", self): the list's own
        Ref extend = getattr(result.get(), BELLA_NAME("extend"));
        Ref done = invoke(extend.get(), {self});
        return result;
    }
    Ref it = iter(self);
    std::int64_t length = 0;
    Ref line;
    while (true) {
        line = next_after(line, it.get());
        if (is_end(line)) break;
        list_append(result.get(), line.get());
        std::int64_t line_length = object_size(line.get());
        line = Ref{};
        if (line_length > hint - length) break;
        length += line_length;
    }
    it = Ref{};
    return result;
}
// _io__IOBase_writelines: a write that fails lets go of the line, then of the iterator, the error going on (RL-829)
Ref io_writelines(Obj self, Args a) {
    onearg(a, "_IOBase.writelines");
    check_closed(self);
    Ref iter = bella::iter(a.pos(0));
    Ref line;
    while (true) {
        line = next_after(line, iter.get());
        if (is_end(line)) break;
        try {
            while (true) {                       // "do { res = write(line); } while (res == NULL && _PyIO_trap_eintr());" (RL-656)
                try {
                    Ref res = call_method(self, BELLA_NAME("write"), {line.get()});
                    break;
                } catch (const PyError& e) {
                    if (!trap_eintr(e)) rethrow(e);
                }
            }
        } catch (...) {
            line = Ref{};
            iter = Ref{};
            throw;
        }
        line = Ref{};                            // Py_DECREF(line) before the next tp_iternext (RL-782)
    }
    iter = Ref{};
    return none_ref();
}
Ref io_dict_get(Obj self) { return instance_dict_of(self); }   // PyObject_GenericGetDict

// ---- _RawIOBase ----

Ref raw_read(Obj self, Args a) {
    clinic(a, "read", "_RawIOBase.read", 0, 1);
    std::int64_t n = a.npos > 0 ? ssize_arg(a.pos(0)) : -1;
    if (n < 0) return call_method(self, BELLA_NAME("readall"));
    Ref b = invoke(Obj::of(types().bytearray), {Obj::small(n)});
    Ref res = call_method(self, BELLA_NAME("readinto"), {b.get()});
    if (res.get() == None()) {
        b = Ref{};
        return res;
    }
    std::int64_t bytes_filled = index_value(res.get(), "ValueError");
    res = Ref{};
    if (bytes_filled < 0 || bytes_filled > n)
        raise_new("ValueError", "readinto returned " + std::to_string(bytes_filled) + " outside buffer size " + std::to_string(n));
    auto* buffer = static_cast<BytesObject*>(b.get().object());   // PyByteArray_Resize: back up to the count too (RL-1153)
    if (buffer->data.size() != static_cast<std::size_t>(bytes_filled) && buffer->exports > 0)
        raise_new("BufferError", "Existing exports of data: object cannot be re-sized");
    buffer->data.resize(static_cast<std::size_t>(bytes_filled));   // what CPython adds is uninitialised; zero here
    res = call_method(b.get(), BELLA_NAME("take_bytes"));
    b = Ref{};
    return res;
}
Ref raw_readall(Obj self, Args a) {
    noargs(a, "_RawIOBase.readall");
    std::string got;
    while (true) {
        Ref data;
        try {
            data = call_method(self, BELLA_NAME("read"), {Obj::small(DEFAULT_BUFFER_SIZE)});
        } catch (const PyError& e) {
            if (trap_eintr(e)) continue;         // what was read so far is kept (RL-654)
            rethrow(e);
        }
        if (data.get() == None()) {
            if (got.empty()) return data;
            break;
        }
        if (!is_bytes(data.get())) {
            data = Ref{};
            raise_new("TypeError", "read() should return bytes");
        }
        if (octets(data.get()).empty()) break;
        got += octets(data.get());
    }
    return bytes_new(got);
}
Ref raw_readinto(Obj, Args a) {                  // METH_VARARGS
    if (a.nkw != 0) raise_new("TypeError", "_RawIOBase.readinto() takes no keyword arguments");
    raise_bare("NotImplementedError");
}
Ref raw_write(Obj, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "_RawIOBase.write() takes no keyword arguments");
    raise_bare("NotImplementedError");
}

// ---- _BufferedIOBase ----

// Py_buffer(accept={rwbuffer}): PyObject_GetBuffer(PyBUF_WRITABLE), held until the clinic's PyBuffer_Release: the bytearray the
// octets are in, the first and how many (a bytearray's own, or a writable view's with its items next to each other)
struct Writable {
    Ref exporter;                                // what holds the export: the object given
    Ref target;                                  // the bytearray the octets are in
    std::int64_t first = 0, length = 0;
};
Writable rw_buffer(Obj value, const char* method, const char* argument = "argument") {
    Writable w;
    if (is_kind(value, Kind::ByteArray)) {
        Obj args[] = {value, Obj::small(1)};
        i_buffer_export(Obj{}, Args{args, 2});
        w.exporter = Ref::share(value);
        w.target = Ref::share(value);
        w.length = static_cast<std::int64_t>(octets(value).size());
        return w;
    }
    if (is_memoryview(value)) {
        Ref found = i_view_target(Obj{}, Args{&value, 1});
        if (found.get() != None()) {
            auto& items = static_cast<Tuple*>(found.get().object())->items;
            Obj args[] = {value, Obj::small(1)};
            i_buffer_export(Obj{}, Args{args, 2});
            w.exporter = Ref::share(value);
            w.target = Ref::share(items[0]);
            w.first = index_value(items[1]);
            w.length = index_value(items[2]);
            return w;
        }
    } else if (!is_bytes(value) && !type_lookup(type_of(value), BELLA_NAME("__buffer__")).is_unset()) {
        throw NotImplemented("[P2+] the buffer protocol (__buffer__)");
    }
    raise_new("TypeError", std::string(method) + "() " + argument + " must be read-write bytes-like object, not " +
                               (value == None() ? std::string("None") : cut_utf8(type_of(value)->name, 50)));   // _PyArg_BadArgument (RL-1182)
}
void release_buffer(const Writable& w) {         // PyBuffer_Release
    Obj args[] = {w.exporter.get(), Obj::small(-1)};
    i_buffer_export(Obj{}, Args{args, 2});
}
// _bufferediobase_readinto_generic: read() or read1() of the buffer's length, its octets copied in
Ref readinto_generic(Obj self, Args a, const char* qualname, const char* method, const Str* read) {
    onearg(a, qualname);
    Writable w = rw_buffer(a.pos(0), method);
    try {
        Ref data = call_method(self, read, {int_from_i64(w.length).get()});
        if (!is_bytes(data.get())) {
            data = Ref{};
            raise_new("TypeError", "read() should return bytes");
        }
        std::int64_t len = static_cast<std::int64_t>(octets(data.get()).size());
        if (len > w.length) {
            std::string message = "read() returned too much data: " + std::to_string(w.length) + " bytes requested, " +
                                  std::to_string(len) + " returned";
            data = Ref{};
            raise_new("ValueError", message);
        }
        auto* target = static_cast<BytesObject*>(w.target.get().object());
        target->data.replace(static_cast<std::size_t>(w.first), static_cast<std::size_t>(len), octets(data.get()));   // memcpy
        data = Ref{};
        release_buffer(w);
        return int_from_i64(len);
    } catch (...) {
        release_buffer(w);
        throw;
    }
}
Ref buffered_readinto(Obj self, Args a) {
    return readinto_generic(self, a, "_BufferedIOBase.readinto", "readinto", BELLA_NAME("read"));
}
Ref buffered_readinto1(Obj self, Args a) {
    return readinto_generic(self, a, "_BufferedIOBase.readinto1", "readinto1", BELLA_NAME("read1"));
}
Ref buffered_detach(Obj, Args a) {
    no_arguments(a, "detach");
    unsupported("detach");
}
Ref buffered_read(Obj, Args a) {
    defining_class_args(a, "read", {""}, 0, 1);
    if (a.npos > 0) c_int_arg(a.pos(0));
    unsupported("read");
}
Ref buffered_read1(Obj, Args a) {
    defining_class_args(a, "read1", {""}, 0, 1);
    if (a.npos > 0) c_int_arg(a.pos(0));
    unsupported("read1");
}
Ref buffered_write(Obj, Args a) {
    defining_class_args(a, "write", {""}, 1, 1);
    unsupported("write");
}

// ---- _TextIOBase ----

Ref text_detach(Obj, Args a) {
    no_arguments(a, "detach");
    unsupported("detach");
}
Ref text_read(Obj, Args a) {
    defining_class_args(a, "read", {""}, 0, 1);
    if (a.npos > 0) c_int_arg(a.pos(0));         // size: int = -1, converted before the refusal (RL-740)
    unsupported("read");
}
Ref text_readline(Obj, Args a) {
    defining_class_args(a, "readline", {""}, 0, 1);
    if (a.npos > 0) c_int_arg(a.pos(0));
    unsupported("readline");
}
Ref text_write(Obj, Args a) {                    // s: str, a C string: a str, in UTF-8, with no NUL
    defining_class_args(a, "write", {""}, 1, 1);
    Obj s = a.pos(0);
    if (!is_subclass(type_of(s), types().str)) raise_new("TypeError", "write() argument 1 must be str, not " + bad_argument_type(s));
    Ref encode = Ref::share(type_lookup(types().str, BELLA_NAME("encode")));   // PyUnicode_AsUTF8AndSize: its UnicodeEncodeError
    Ref utf8 = str_new("utf-8");
    Ref encoded = invoke(encode.get(), {s, utf8.get()});
    if (octets(encoded.get()).find('\0') != std::string::npos) raise_new("ValueError", "embedded null character");
    unsupported("write");
}
Ref text_none(Obj) { return none_ref(); }

// ---- StringIO (stringio.c) ----

// _PyIO_find_line_ending over the code points [start, end): the length of the first line with its ending, or -1 with `consumed`
// how much holds no ending. The C reads the NUL its caller put at `end`, which decides a '\r' just before it in universal mode
template <class At>
std::int64_t find_line_ending_at(bool translated, bool universal, std::u32string_view readnl, At start, std::int64_t len,
                                 std::int64_t* consumed) {
    auto find = [&](std::int64_t from, char32_t ch) -> std::int64_t {
        for (std::int64_t i = from; i < len; ++i)
            if (start[i] == ch) return i;
        return -1;
    };
    if (translated) {                            // newlines are already translated: only \n
        std::int64_t at = find(0, U'\n');
        if (at >= 0) return at + 1;
        *consumed = len;
        return -1;
    }
    if (universal) {                             // any of \r, \r\n, \n
        std::int64_t s = 0;
        while (true) {
            while (s < len && start[s] > U'\r') ++s;
            if (s >= len) {
                *consumed = len;
                return -1;
            }
            char32_t ch = start[s++];
            if (ch == U'\n') return s;
            if (ch == U'\r') return (s < len ? start[s] : U'\0') == U'\n' ? s + 1 : s;
        }
    }
    std::int64_t nl_len = static_cast<std::int64_t>(readnl.size());
    if (nl_len == 1) {
        std::int64_t at = find(0, readnl[0]);
        if (at >= 0) return at + 1;
        *consumed = len;
        return -1;
    }
    std::int64_t s = 0, e = len - (nl_len - 1);
    if (e < s) e = s;
    while (s < e) {
        std::int64_t at = find(s, readnl[0]);
        if (at < 0 || at >= e) break;
        std::int64_t i = 1;
        for (; i < nl_len; ++i)
            if (start[at + i] != readnl[static_cast<std::size_t>(i)]) break;
        if (i == nl_len) return at + nl_len;
        s = at + 1;
    }
    std::int64_t at = find(e, readnl[0]);
    *consumed = at < 0 ? len : at;
    return -1;
}
std::int64_t find_line_ending(bool translated, bool universal, std::u32string_view readnl, const char32_t* start, std::int64_t len,
                              std::int64_t* consumed) {
    return find_line_ending_at(translated, universal, readnl, start, len, consumed);
}
struct StrAt {                                   // a str's code points from `from` on, read in place (PyUnicode_READ)
    const Str* s;
    std::int64_t from;
    char32_t operator[](std::int64_t i) const { return s->at(static_cast<std::size_t>(from + i)); }
};
std::int64_t find_line_ending_in(bool translated, bool universal, std::u32string_view readnl, const Str* s, std::int64_t from,
                                 std::int64_t end, std::int64_t* consumed) {
    return find_line_ending_at(translated, universal, readnl, StrAt{s, from}, end - from, consumed);
}

StringIOObject* sio(Obj self) { return static_cast<StringIOObject*>(self.object()); }
void sio_initialized(const StringIOObject* s) {  // CHECK_INITIALIZED
    if (!s->ok) raise_new("ValueError", "I/O operation on uninitialized object");
}
void sio_open(const StringIOObject* s) {         // CHECK_CLOSED
    if (s->closed) raise_new("ValueError", "I/O operation on closed file");
}
void sio_checks(const StringIOObject* s) {
    sio_initialized(s);
    sio_open(s);
}
bool is_str(Obj v) { return v.is_object() && is_subclass(type_of(v), types().str); }   // PyUnicode_Check
std::u32string code_points(Obj v) {              // a str's code points, a subclass's instance's as its data
    const Str* s = static_cast<const Str*>(v.object());
    std::u32string out;
    out.reserve(s->length);
    for (std::size_t i = 0; i < s->length; ++i) out.push_back(s->at(i));
    return out;
}

// ---- IncrementalNewlineDecoder (textio.c) ----

NLDecoderObject* nld(Obj self) { return static_cast<NLDecoderObject*>(self.object()); }
constexpr int SEEN_CR = 1, SEEN_LF = 2, SEEN_CRLF = 4, SEEN_ALL = 7;
void nld_check(const NLDecoderObject* d) {       // CHECK_INITIALIZED_DECODER: errors is set from the first __init__ on
    if (d->errors.is_unset()) raise_new("ValueError", "IncrementalNewlineDecoder.__init__() not called");
}
void check_decoded(Obj decoded) {                // check_decoded: a str, or a subclass's instance
    if (!is_str(decoded)) raise_new("TypeError", "decoder should return a string result, not '" + tp_name_200(decoded) + "'");
}
// PyUnicode_Substring with 0 <= from <= to <= the length: the string itself when it is all of an exact str, else the characters
// in a new one of the narrowest kind (a single Latin-1 character, or none, the shared one)
Ref substring(Obj v, std::int64_t from, std::int64_t to) {
    const Str* s = static_cast<const Str*>(v.object());
    if (from == 0 && to == static_cast<std::int64_t>(s->length) && is_exact_str(v)) return Ref::share(v);
    if (s->ascii) return str_new(std::string_view(s->text).substr(static_cast<std::size_t>(from), static_cast<std::size_t>(to - from)));
    std::u32string cps;
    cps.reserve(static_cast<std::size_t>(to - from));
    for (std::int64_t i = from; i < to; ++i) cps.push_back(s->at(static_cast<std::size_t>(i)));
    return str_from_codepoints(cps);
}
// _PyIncrementalNewlineDecoder_decode: the decoder's own result wherever nothing is changed (RL-714). The quick tests are the
// C's memchr over the string's code units (PyUnicode_DATA: a wide string may hold the byte inside another character)
Ref nl_decode_impl(Obj self, Obj input, bool final) {
    NLDecoderObject* d = nld(self);
    nld_check(d);
    Ref output = d->decoder != None() ? call_method(d->decoder, BELLA_NAME("decode"), {input, boolean(final)}) : Ref::share(input);
    check_decoded(output.get());
    auto len = static_cast<std::int64_t>(static_cast<const Str*>(output.get().object())->length);
    if (d->pendingcr && (final || len > 0)) {    // the CR held back from the last pass, put in front
        const Str* s = static_cast<const Str*>(output.get().object());
        std::u32string cps;
        cps.reserve(static_cast<std::size_t>(len) + 1);
        cps.push_back(U'\r');
        for (std::int64_t i = 0; i < len; ++i) cps.push_back(s->at(static_cast<std::size_t>(i)));
        output = str_from_codepoints(cps);
        d->pendingcr = false;
        ++len;
    }
    if (!final && len > 0 && static_cast<const Str*>(output.get().object())->at(static_cast<std::size_t>(len - 1)) == U'\r') {
        output = substring(output.get(), 0, len - 1);   // the last CR held back: readline() then has \r\n in one pass
        d->pendingcr = true;
        --len;
    }
    if (len == 0) return output;
    const Str* s = static_cast<const Str*>(output.get().object());
    auto rd = [s, len](std::int64_t i) -> char32_t { return i < len ? s->at(static_cast<std::size_t>(i)) : U'\0'; };   // the NUL past the end
    const std::string_view units = s->code_units();
    int seennl = d->seennl;
    bool only_lf = false;
    if (seennl == SEEN_LF || seennl == 0) only_lf = units.find('\r') == std::string_view::npos;
    if (only_lf) {                               // no translating to do: a scan for a "\n" if none was seen yet
        if (seennl == 0 && units.find('\n') != std::string_view::npos) {
            if (s->width == 1) {
                seennl |= SEEN_LF;
            } else {
                for (std::int64_t i = 0; i < len; ++i)
                    if (rd(i) == U'\n') {
                        seennl |= SEEN_LF;
                        break;
                    }
            }
        }
    } else if (!d->translate) {
        if (seennl != SEEN_ALL) {
            std::int64_t i = 0;
            for (;;) {
                while (rd(i) > U'\r') ++i;
                char32_t c = rd(i++);
                if (c == U'\n') {
                    seennl |= SEEN_LF;
                } else if (c == U'\r') {
                    if (rd(i) == U'\n') {
                        seennl |= SEEN_CRLF;
                        ++i;
                    } else {
                        seennl |= SEEN_CR;
                    }
                }
                if (i >= len) break;
                if (seennl == SEEN_ALL) break;
            }
        }
    } else {                                     // translated, into a new string
        std::u32string translated;
        translated.reserve(static_cast<std::size_t>(len));
        std::int64_t in = 0;
        for (;;) {
            char32_t c;
            while ((c = rd(in++)) > U'\r') translated.push_back(c);
            if (c == U'\n') {
                translated.push_back(U'\n');
                seennl |= SEEN_LF;
                continue;
            }
            if (c == U'\r') {
                if (rd(in) == U'\n') {
                    ++in;
                    seennl |= SEEN_CRLF;
                } else {
                    seennl |= SEEN_CR;
                }
                translated.push_back(U'\n');
                continue;
            }
            if (in > len) break;
            translated.push_back(c);
        }
        output = str_from_codepoints(translated);
    }
    d->seennl |= seennl;
    return output;
}
// PyArg_ParseTuple's "K" of a state's flag: the low 64 bits of an int or of what __index__ gives, a warning past them (RL-741);
// any refusal is the format's own message
std::uint64_t format_k(Obj v, const char* message) {
    if (!is_int(v) && type_lookup(type_of(v), BELLA_NAME("__index__")).is_unset()) raise_new("TypeError", message);
    Ref i = int_index_of(v);
    bool negative = false;
    std::vector<std::uint64_t> words;
    int_words(i.get(), negative, words);
    std::uint64_t low = words.empty() ? 0 : words[0];
    bool in_range = words.size() <= 1 && (!negative || low <= (std::uint64_t{1} << 63));   // -2**63 <= v < 2**64
    if (negative) low = ~low + 1;                // the low 64 bits of a negative number
    if (!in_range) warn_ex("DeprecationWarning", "integer value out of range");
    return low;
}
Ref u64_int(std::uint64_t v) { return int_from_words(false, {v}); }
Ref nld_init(Obj self, Args a) {                 // decoder, translate (a truth, converted first, RL-792), errors="strict"
    Obj decoder, translate, errors = absent();
    Ref held;
    if (a.nkw == 0 && a.npos >= 2 && a.npos <= 3) {
        decoder = a.pos(0);
        translate = a.pos(1);
        if (a.npos > 2) errors = a.pos(2);
    } else {
        held = clinic_unpack("IncrementalNewlineDecoder", {"decoder", "translate", "errors"}, 0, 2, 3, a);
        auto& items = static_cast<List*>(held.get().object())->items;
        decoder = items[0];
        translate = items[1];
        errors = items[2];
    }
    bool tr = truth(translate);
    NLDecoderObject* d = nld(self);
    // errors stored first, then the decoder: an object initialised again is never seen uninitialised (RL-874)
    Ref e = errors == absent() ? Ref::share(Obj::of(BELLA_NAME("strict"))) : Ref::share(errors);
    decref(std::exchange(d->errors, e.release()));
    incref(decoder);
    decref(std::exchange(d->decoder, decoder));
    d->translate = tr;
    d->seennl = 0;
    d->pendingcr = false;
    return none_ref();
}
Ref nld_decode(Obj self, Args a) {
    Obj input, final_obj = absent();
    Ref held;
    if (a.nkw == 0 && a.npos >= 1 && a.npos <= 2) {
        input = a.pos(0);
        if (a.npos > 1) final_obj = a.pos(1);
    } else {
        held = clinic_unpack("decode", {"input", "final"}, 0, 1, 2, a);
        auto& items = static_cast<List*>(held.get().object())->items;
        input = items[0];
        final_obj = items[1];
    }
    bool final = final_obj != absent() && truth(final_obj);
    return nl_decode_impl(self, input, final);
}
Ref nld_getstate(Obj self, Args a) {
    noargs(a, "IncrementalNewlineDecoder.getstate");
    NLDecoderObject* d = nld(self);
    nld_check(d);
    Ref buffer;
    std::uint64_t flag = 0;
    if (d->decoder != None()) {
        Ref state = call_method(d->decoder, BELLA_NAME("getstate"));
        if (!is_kind(state.get(), Kind::Tuple)) raise_new("TypeError", "illegal decoder state");
        auto& items = static_cast<Tuple*>(state.get().object())->items;
        if (items.size() != 2) raise_new("TypeError", "illegal decoder state");
        buffer = Ref::share(items[0]);
        flag = format_k(items[1], "illegal decoder state");
    } else {
        buffer = bytes_new("");
    }
    flag <<= 1;                                  // an unsigned long long's shift: the top bit goes (RL-723)
    if (d->pendingcr) flag |= 1;
    Ref f = u64_int(flag);
    return tuple_new({buffer.get(), f.get()});
}
Ref nld_setstate(Obj self, Args a) {
    onearg(a, "IncrementalNewlineDecoder.setstate");
    NLDecoderObject* d = nld(self);
    nld_check(d);
    Obj state = a.pos(0);
    if (!is_kind(state, Kind::Tuple)) raise_new("TypeError", "state argument must be a tuple");
    auto& items = static_cast<Tuple*>(state.object())->items;
    if (items.size() != 2) raise_new("TypeError", "setstate(): illegal state argument");
    Obj buffer = items[0];
    std::uint64_t flag = format_k(items[1], "setstate(): illegal state argument");
    d->pendingcr = (flag & 1) != 0;
    flag >>= 1;
    if (d->decoder != None()) {                  // what the decoder's method returns is the result (RL-724)
        Ref f = u64_int(flag);
        Ref t = tuple_new({buffer, f.get()});
        return call_method(d->decoder, BELLA_NAME("setstate"), {t.get()});
    }
    return none_ref();
}
Ref nld_reset(Obj self, Args a) {
    noargs(a, "IncrementalNewlineDecoder.reset");
    NLDecoderObject* d = nld(self);
    nld_check(d);
    d->seennl = 0;
    d->pendingcr = false;
    if (d->decoder != None()) return call_method(d->decoder, BELLA_NAME("reset"));
    return none_ref();
}
Ref nld_newlines_get(Obj self) {
    NLDecoderObject* d = nld(self);
    nld_check(d);
    auto s = [](const char* t) { return str_new(t); };
    switch (d->seennl) {
        case SEEN_CR: return s("\r");
        case SEEN_LF: return s("\n");
        case SEEN_CRLF: return s("\r\n");
        case SEEN_CR | SEEN_LF: { Ref x = s("\r"), y = s("\n"); return tuple_new({x.get(), y.get()}); }
        case SEEN_CR | SEEN_CRLF: { Ref x = s("\r"), y = s("\r\n"); return tuple_new({x.get(), y.get()}); }
        case SEEN_LF | SEEN_CRLF: { Ref x = s("\n"), y = s("\r\n"); return tuple_new({x.get(), y.get()}); }
        case SEEN_ALL: { Ref x = s("\r"), y = s("\n"), z = s("\r\n"); return tuple_new({x.get(), y.get(), z.get()}); }
        default: return none_ref();
    }
}

// write_str: through the decoder when reading is universal, \n made the stream's newline when it begins with \r, then at the
// position, past the end padded with NULs
void sio_write_str(StringIOObject* s, Obj obj) {
    Ref decoded = s->decoder.is_unset() ? Ref::share(obj) : nl_decode_impl(s->decoder, obj, true);
    std::u32string text = code_points(decoded.get());
    if (!s->writenl.is_unset()) {                // PyUnicode_Replace(decoded, "\n", writenl)
        std::u32string nl = code_points(s->writenl), out;
        for (char32_t c : text) {
            if (c == U'\n') out += nl;
            else out.push_back(c);
        }
        text = std::move(out);
    }
    auto len = static_cast<std::int64_t>(text.size());
    if (s->pos > INT64_MAX - len) raise_new("OverflowError", "new position too large");
    auto at = static_cast<std::size_t>(s->pos);
    if (at > s->buf.size()) s->buf.resize(at, U'\0');
    if (at + text.size() > s->buf.size()) s->buf.resize(at + text.size());
    s->buf.replace(at, text.size(), text);
    s->pos += len;
    decoded = Ref{};
}
Ref sio_readline(StringIOObject* s, std::int64_t limit) {   // _stringio_readline
    auto size = static_cast<std::int64_t>(s->buf.size());
    if (s->pos >= size) return str_new("");
    const char32_t* start = s->buf.data() + s->pos;
    if (limit < 0 || limit > size - s->pos) limit = size - s->pos;
    std::u32string nl = s->readnl.is_unset() ? std::u32string{} : code_points(s->readnl);
    std::int64_t consumed = 0;
    std::int64_t len = find_line_ending(s->readtranslate, s->readuniversal, nl, start, limit, &consumed);
    if (len < 0) len = limit;
    s->pos += len;
    return str_from_codepoints(std::u32string_view(start, static_cast<std::size_t>(len)));
}
// PyLong_AsLong: an int, or __index__'s answer, within a C long
std::int64_t c_long(Obj v) {
    Ref i = is_int(v) ? Ref::share(v) : int_index_of(v);
    std::int64_t out = 0;
    if (!int_fits_i64(i.get(), out)) raise_new("OverflowError", "Python int too large to convert to C long");
    return out;
}
bool sio_has_dict(Obj self) {                    // self->dict is not NULL
    bool has = false;
    with_attribute_storage(self, [&](auto* inst) { has = inst->dict != nullptr || inst->exposed() || !order_empty(inst); });
    return has;
}

// _io_StringIO___init___impl: the newline checked (a str or None, its UTF-8 up to a NUL one of the four), then the value
void sio_init(StringIOObject* s, Obj value, Obj newline_obj) {
    std::optional<std::string> newline = std::string("\n");
    if (newline_obj == None()) {
        newline.reset();
    } else if (newline_obj != absent()) {
        if (!is_str(newline_obj))
            raise_new("TypeError", "newline must be str or None, not " + tp_name_200(newline_obj));
        Ref encode = Ref::share(type_lookup(types().str, BELLA_NAME("encode")));   // PyUnicode_AsUTF8: its UnicodeEncodeError
        Ref utf8 = str_new("utf-8");
        Ref encoded = invoke(encode.get(), {newline_obj, utf8.get()});
        const std::string& octets_of = octets(encoded.get());
        newline = octets_of.substr(0, octets_of.find('\0'));   // a C string: up to its NUL
    }
    if (newline && !newline->empty() && *newline != "\n" && *newline != "\r" && *newline != "\r\n") {
        Ref shown = repr_of(newline_obj);
        raise_new("ValueError", "illegal newline value: " + name_arg(shown.get())->text);
    }
    bool given = value != absent() && value != None();
    if (given && !is_str(value)) raise_new("TypeError", "initial_value must be str or None, not " + tp_name_200(value));
    s->ok = false;
    decref(std::exchange(s->readnl, Obj{}));
    decref(std::exchange(s->writenl, Obj{}));
    decref(std::exchange(s->decoder, Obj{}));
    if (newline) s->readnl = str_new(*newline).release();
    s->readuniversal = !newline || newline->empty();
    s->readtranslate = !newline;
    if (newline && !newline->empty() && (*newline)[0] == '\r') {
        incref(s->readnl);
        s->writenl = s->readnl;
    }
    if (s->readuniversal) s->decoder = invoke(Obj::of(types().nl_decoder_), {None(), boolean(s->readtranslate)}).release();
    s->buf.clear();
    s->pos = 0;
    if (given && static_cast<const Str*>(value.object())->length > 0) sio_write_str(s, value);
    s->pos = 0;
    s->closed = false;
    s->ok = true;
}

Ref sio_new(Obj self, Args a) {                  // stringio_new under tp_new_wrapper: the arguments are __init__'s
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    return own(new StringIOObject(cls));
}
Ref sio_init_slot(Obj self, Args a) {
    Obj value = absent(), newline = absent();
    if (a.nkw == 0 && a.npos <= 2) {
        if (a.npos > 0) value = a.pos(0);
        if (a.npos > 1) newline = a.pos(1);
        sio_init(sio(self), value, newline);
        return none_ref();
    }
    Ref got = clinic_unpack("StringIO", {"initial_value", "newline"}, 0, 0, 2, a);
    auto& items = static_cast<List*>(got.get().object())->items;
    sio_init(sio(self), items[0], items[1]);
    return none_ref();
}
Ref sio_getvalue(Obj self, Args a) {
    noargs(a, "StringIO.getvalue");
    sio_checks(sio(self));
    return str_from_codepoints(sio(self)->buf);
}
Ref sio_tell(Obj self, Args a) {
    noargs(a, "StringIO.tell");
    sio_checks(sio(self));
    return int_from_i64(sio(self)->pos);
}
Ref sio_read(Obj self, Args a) {
    clinic(a, "read", "StringIO.read", 0, 1);
    std::int64_t size = a.npos > 0 ? optional_ssize(a.pos(0), -1) : -1;
    StringIOObject* s = sio(self);
    sio_checks(s);
    std::int64_t n = static_cast<std::int64_t>(s->buf.size()) - s->pos;
    if (size < 0 || size > n) size = n < 0 ? 0 : n;
    if (size == 0) return str_new("");
    Ref out = str_from_codepoints(std::u32string_view(s->buf.data() + s->pos, static_cast<std::size_t>(size)));
    s->pos += size;
    return out;
}
Ref sio_readline_m(Obj self, Args a) {
    clinic(a, "readline", "StringIO.readline", 0, 1);
    std::int64_t size = a.npos > 0 ? optional_ssize(a.pos(0), -1) : -1;
    sio_checks(sio(self));
    return sio_readline(sio(self), size);
}
Ref sio_truncate(Obj self, Args a) {
    clinic(a, "truncate", "StringIO.truncate", 0, 1);
    StringIOObject* s = sio(self);
    sio_checks(s);
    std::int64_t size = s->pos;
    if (a.npos > 0 && a.pos(0) != None()) {
        size = c_long(a.pos(0));
        if (size < 0) raise_new("ValueError", "negative pos value " + std::to_string(size));
    }
    if (size < static_cast<std::int64_t>(s->buf.size())) s->buf.resize(static_cast<std::size_t>(size));
    return int_from_i64(size);
}
Ref sio_seek(Obj self, Args a) {
    clinic(a, "seek", "StringIO.seek", 1, 2);
    std::int64_t pos = ssize_arg(a.pos(0));
    int whence = a.npos > 1 ? c_int_arg(a.pos(1)) : 0;
    StringIOObject* s = sio(self);
    sio_checks(s);
    if (whence != 0 && whence != 1 && whence != 2)
        raise_new("ValueError", "Invalid whence (" + std::to_string(whence) + ", should be 0, 1 or 2)");
    if (pos < 0 && whence == 0) raise_new("ValueError", "Negative seek position " + std::to_string(pos));
    if (whence != 0 && pos != 0) raise_new("OSError", "Can't do nonzero cur-relative seeks");
    if (whence == 1) pos = s->pos;
    else if (whence == 2) pos = static_cast<std::int64_t>(s->buf.size());
    s->pos = pos;
    return int_from_i64(pos);
}
Ref sio_write(Obj self, Args a) {
    onearg(a, "StringIO.write");
    StringIOObject* s = sio(self);
    sio_initialized(s);
    Obj obj = a.pos(0);
    if (!is_str(obj)) raise_new("TypeError", "string argument expected, got '" + type_of(obj)->name + "'");
    sio_open(s);
    std::int64_t size = static_cast<std::int64_t>(static_cast<const Str*>(obj.object())->length);
    if (size > 0) sio_write_str(s, obj);
    return int_from_i64(size);
}
Ref sio_close(Obj self, Args a) {
    noargs(a, "StringIO.close");
    StringIOObject* s = sio(self);
    s->closed = true;
    std::u32string().swap(s->buf);               // "Free up some memory"
    decref(std::exchange(s->readnl, Obj{}));
    decref(std::exchange(s->writenl, Obj{}));
    decref(std::exchange(s->decoder, Obj{}));
    return none_ref();
}
Ref sio_true(Obj self, const char* qualname, Args a) {
    noargs(a, qualname);
    sio_checks(sio(self));
    return Ref::steal(boolean(true));
}
Ref sio_readable(Obj self, Args a) { return sio_true(self, "StringIO.readable", a); }
Ref sio_writable(Obj self, Args a) { return sio_true(self, "StringIO.writable", a); }
Ref sio_seekable(Obj self, Args a) { return sio_true(self, "StringIO.seekable", a); }
Ref sio_getstate(Obj self, Args a) {
    noargs(a, "StringIO.__getstate__");
    StringIOObject* s = sio(self);
    sio_checks(s);
    Ref initvalue = str_from_codepoints(s->buf);
    Ref dict;
    if (sio_has_dict(self)) {                    // PyDict_Copy
        Ref own_dict = instance_dict_of(self);
        dict = dict_new();
        dict_update(dict.get(), own_dict.get());
    } else {
        dict = none_ref();
    }
    Ref position = int_from_i64(s->pos);
    return tuple_new({initvalue.get(), s->readnl.is_unset() ? None() : s->readnl, position.get(), dict.get()});
}
Ref sio_setstate(Obj self, Args a) {
    onearg(a, "StringIO.__setstate__");
    StringIOObject* s = sio(self);
    sio_open(s);                                 // CHECK_CLOSED alone, before the state is looked at (RL-595)
    Obj state = a.pos(0);
    if (!is_kind(state, Kind::Tuple) || static_cast<Tuple*>(state.object())->items.size() < 4)
        raise_new("TypeError", tp_name_200(self) + ".__setstate__ argument should be 4-tuple, got " + tp_name_200(state));
    auto& items = static_cast<Tuple*>(state.object())->items;
    Ref value = Ref::share(items[0]), newline = Ref::share(items[1]);   // PyTuple_GetSlice(state, 0, 2)
    sio_init(s, value.get(), newline.get());
    s->buf = is_str(items[0]) ? code_points(items[0]) : std::u32string{};   // the text as given: what __init__ wrote is replaced
    Obj position = items[2];
    if (!is_int(position)) raise_new("TypeError", "third item of state must be an integer, got " + tp_name_200(position));
    std::int64_t pos = ssize_arg(position);
    if (pos < 0) raise_new("ValueError", "position value cannot be negative");
    s->pos = pos;
    Obj dict = items[3];
    if (dict != None()) {
        if (!is_subclass(type_of(dict), types().dict))
            raise_new("TypeError", "fourth item of state should be a dict, got a " + tp_name_200(dict));
        if (sio_has_dict(self)) {
            Ref own_dict = instance_dict_of(self);
            dict_update(own_dict.get(), dict);
        } else {
            instance_dict_set(self, dict);
        }
    }
    return none_ref();
}
Ref sio_closed_get(Obj self) {
    sio_initialized(sio(self));
    return Ref::steal(boolean(sio(self)->closed));
}
Ref sio_line_buffering_get(Obj self) {
    sio_checks(sio(self));
    return Ref::steal(boolean(false));
}
Ref sio_newlines_get(Obj self) {
    sio_checks(sio(self));
    if (sio(self)->decoder.is_unset()) return none_ref();
    return getattr(sio(self)->decoder, BELLA_NAME("newlines"));
}
Ref sio_next_slot(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __next__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    Ref v = stringio_iternext(self);
    if (!is_end(v)) return v;
    Ref exc = invoke(Obj::of(exception_class("StopIteration")), {});
    raise(exc.get());
}
// ---- FileIO (fileio.c) ----

Ref str_utf8(Obj v) {                            // PyUnicode_AsUTF8AndSize: str.encode's own, with its UnicodeEncodeError
    Ref encode = Ref::share(type_lookup(types().str, BELLA_NAME("encode")));
    Ref utf8 = str_new("utf-8");
    return invoke(encode.get(), {v, utf8.get()});
}

FileIOObject* fio(Obj self) { return static_cast<FileIOObject*>(self.object()); }
constexpr std::int64_t SMALLCHUNK = 8192;        // fileio.c
constexpr std::int64_t LARGE_BUFFER_CUTOFF_SIZE = 65536;
constexpr std::int64_t READ_MAX = INT64_MAX;     // _PY_READ_MAX and _PY_WRITE_MAX: PY_SSIZE_T_MAX off Windows

[[noreturn]] void err_closed() { raise_new("ValueError", "I/O operation on closed file"); }

// PyErr_SetFromErrnoWithFilenameObject: a handler that raises at EINTR goes first (Python/errors.c), then errno's own class
[[noreturn]] void raise_errno(int code, Obj filename = Obj{}) {
    if (code == EINTR) check_signals();
    Ref number = int_from_i64(code), text = str_new(std::strerror(code));
    Ref exc = filename.is_unset() ? invoke(Obj::of(exception_class("OSError")), {number.get(), text.get()})
                                  : invoke(Obj::of(exception_class("OSError")), {number.get(), text.get(), filename});
    raise(exc.get());
}
// _Py_read and _Py_write: again after a signal whose handlers raise nothing (PEP 475); an error raised, but EAGAIN, which the
// callers turn into None (they clear the error _Py_read set): -1 with errno EAGAIN
std::int64_t py_read(int fd, char* buf, std::int64_t count) {
    if (count > READ_MAX) count = READ_MAX;
    for (;;) {
        errno = 0;
        ssize_t n = ::read(fd, buf, static_cast<std::size_t>(count));
        int err = errno;
        if (n >= 0) return n;
        if (err == EINTR) {
            check_signals();
            continue;
        }
        if (err == EAGAIN) return -1;
        raise_errno(err);
    }
}
std::int64_t py_write(int fd, const char* buf, std::int64_t count) {
    if (count > READ_MAX) count = READ_MAX;
    for (;;) {
        errno = 0;
        ssize_t n = ::write(fd, buf, static_cast<std::size_t>(count));
        int err = errno;
        if (n >= 0) return n;
        if (err == EINTR) {
            check_signals();
            continue;
        }
        if (err == EAGAIN) return -1;
        raise_errno(err);
    }
}
// PyLong_AsInt: an int, or __index__'s answer, within a C int
int c_int(Obj v) {
    Ref i = is_int(v) ? Ref::share(v) : int_index_of(v);
    std::int64_t out = 0;
    if (!int_fits_i64(i.get(), out) || out < INT32_MIN || out > INT32_MAX) raise_new("OverflowError", "Python int too large to convert to C int");
    return static_cast<int>(out);
}
// _PyType_Name: tp_name after its last dot
std::string short_type_name(Obj v) {
    const std::string& n = type_of(v)->name;
    std::size_t dot = n.rfind('.');
    return dot == std::string::npos ? n : n.substr(dot + 1);
}
// "%.{limit}s" of a C string in PyUnicode_FromFormat: its first `limit` bytes, and of those the characters that are whole
std::string cut_utf8(const std::string& s, std::size_t limit) {
    if (s.size() <= limit) return s;
    std::size_t end = limit;
    std::size_t start = end;
    while (start > 0 && (static_cast<unsigned char>(s[start - 1]) & 0xC0) == 0x80) --start;   // back over continuation bytes
    if (start > 0) {
        unsigned char lead = static_cast<unsigned char>(s[start - 1]);
        std::size_t need = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
        if (start - 1 + need > end) end = start - 1;   // the last character is cut: left out
    }
    return s.substr(0, end);
}
// PyOS_FSPath: a str or bytes as it is, else what the type's __fspath__ gives, which must be one of the two. A lookup that raised
// is no __fspath__: the C sets its TypeError over that error (no context)
Ref fs_path(Obj path) {
    if (is_str(path) || is_bytes(path)) return Ref::share(path);
    Ref func;
    bool found = false;
    try {
        Obj attr = type_lookup(type_of(path), BELLA_NAME("__fspath__"));
        if (!attr.is_unset()) {
            func = descr_get(attr, path, Obj::of(type_of(path)));
            found = func.get() != None();
        }
    } catch (const PyError&) {
        found = false;
    }
    if (!found) raise_new("TypeError", "expected str, bytes or os.PathLike object, not " + cut_utf8(short_type_name(path), 200));
    Ref result = invoke(func.get(), {});
    func = Ref{};
    if (!is_str(result.get()) && !is_bytes(result.get()))
        raise_new("TypeError", "expected " + cut_utf8(short_type_name(path), 200) + ".__fspath__() to return str or bytes, not " +
                                   cut_utf8(short_type_name(result.get()), 200));
    return result;
}
}  // namespace
// PyUnicode_FSConverter: the path's octets, a bytes's own or a str's in the file system's encoding, with no NUL
Ref fs_converter(Obj arg) {
    Ref path = fs_path(arg);
    Ref output = is_bytes(path.get()) ? path : fs_encode(path.get());
    path = Ref{};
    if (octets(output.get()).find('\0') != std::string::npos) raise_new("ValueError", "embedded null byte");
    return output;
}
namespace {
// a read-only Py_buffer (PyBUF_SIMPLE), held until it is let go: a bytes's octets, a bytearray's or a memoryview's where they are
struct ReadBuffer {
    Ref exporter;                                // a bytearray or a view: its export is held
    std::string_view data;
    ReadBuffer(const ReadBuffer&) = delete;
    ReadBuffer& operator=(const ReadBuffer&) = delete;
    explicit ReadBuffer(Obj value) {
        if (is_bytes(value)) {
            data = octets(value);
            return;
        }
        if (is_kind(value, Kind::ByteArray) || is_memoryview(value)) {
            std::string_view view = is_memoryview(value) ? simple_view(value) : std::string_view(bytes_data(value));
            Obj args[] = {value, Obj::small(1)};
            i_buffer_export(Obj{}, Args{args, 2});
            exporter = Ref::share(value);
            data = view;
            return;
        }
        if (!type_lookup(type_of(value), BELLA_NAME("__buffer__")).is_unset()) throw NotImplemented("[P2+] the buffer protocol (__buffer__)");
        raise_new("TypeError", "a bytes-like object is required, not '" + cut_utf8(type_of(value)->name, 100) + "'");
    }
    ~ReadBuffer() {                              // PyBuffer_Release
        if (exporter.get().is_unset()) return;
        Obj args[] = {exporter.get(), Obj::small(-1)};
        try {
            i_buffer_export(Obj{}, Args{args, 2});
        } catch (...) {
        }
    }
};
struct WritableHold {                            // the clinic's PyBuffer_Release of a Py_buffer(accept={rwbuffer})
    Writable w;
    ~WritableHold() {
        try {
            release_buffer(w);
        } catch (...) {
        }
    }
};

// fileio_dealloc_warn: the ResourceWarning about `source` of a file finalized open; a warning the filters made an error is
// reported as unraisable about this file, any other error dropped (the C puts back the error it saved)
void fileio_dealloc_warn(Obj self, Obj source) {
    FileIOObject* f = fio(self);
    if (f->fd < 0 || !f->closefd) return;
    std::optional<PyError> warned;
    try {
        Ref shown = repr_of(source);
        Ref message = str_new("unclosed file " + name_arg(shown.get())->text);
        Obj args[] = {message.get(), source};
        i_resource_warning(Obj{}, Args{args, 2});
    } catch (const PyError& e) {
        if (is_subclass(type_of(e.exc.get()), exception_class("Warning"))) warned.emplace(e);
    }
    if (warned) report_unraisable("Exception ignored while finalizing file ", self, *warned);
}
// internal_close: the descriptor let go first, the stat with it, then close()'s error
void internal_close(FileIOObject* f) {
    int err = 0, save_errno = 0;
    if (f->fd >= 0) {
        int fd = std::exchange(f->fd, -1);
        err = ::close(fd);
        if (err < 0) save_errno = errno;
    }
    f->has_stat = false;
    if (err < 0) raise_errno(save_errno);
}
// portable_lseek learns seekability even when the caller clears a failed probe.
off_t seek_fd(FileIOObject* f, std::int64_t pos, int whence) {
    off_t res = ::lseek(f->fd, static_cast<off_t>(pos), whence);
    if (f->seekable < 0) f->seekable = res >= 0 ? 1 : 0;
    return res;
}
Ref portable_lseek(FileIOObject* f, Obj posobj, int whence, bool suppress_pipe_error) {
    std::int64_t pos = posobj.is_unset() ? 0 : c_long(posobj);
    off_t res = seek_fd(f, pos, whence);
    int err = errno;
    if (res < 0) {
        if (suppress_pipe_error && err == ESPIPE) res = 0;
        else raise_errno(err);
    }
    return int_from_i64(res);
}
const char* mode_string(const FileIOObject* f) {
    if (f->created) return f->readable ? "xb+" : "xb";
    if (f->appending) return f->readable ? "ab+" : "ab";
    if (f->readable) return f->writable ? (f->truncate ? "wb+" : "rb+") : "rb";
    return "wb";
}

Ref fio_new(Obj self, Args a) {                  // fileio_new under tp_new_wrapper: the arguments are __init__'s
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    return own(new FileIOObject(cls));
}
// _io_FileIO___init___impl
void fio_init(Obj self, Obj nameobj, const std::string& mode, bool closefd, Obj opener) {
    FileIOObject* f = fio(self);
    if (f->fd >= 0) {
        if (f->closefd) internal_close(f);       // "Have to close the existing file first."
        else f->fd = -1;
    }
    if (type_of(nameobj) == types().bool_) warn_ex("RuntimeWarning", "bool is used as a file descriptor");   // PyBool_Check
    int fd = -1;
    bool converted = false;
    if (!is_exact_str(nameobj) && type_of(nameobj) != types().bytes) {
        try {                                    // PyLong_AsInt, whose error is cleared: the name is a path then
            fd = c_int(nameobj);
            converted = true;
        } catch (const PyError&) {
            fd = -1;
        }
    }
    if (converted && fd < 0) raise_new("ValueError", "negative file descriptor");
    Ref stringobj;
    if (fd < 0) stringobj = fs_converter(nameobj);
    bool rwa = false, plus = false;
    int flags = 0;
    // the access flags are zeroed where the object is made (fileio_new) and only set here: a second __init__ adds to what the
    // first left, and one whose mode is refused leaves what it set (RL-858)
    // a mode refused goes to the C's error path, which frees the open's stat (RL-1185)
    auto bad_mode = [f] {
        f->has_stat = false;
        raise_new("ValueError", "Must have exactly one of create/read/write/append mode and at most one plus");
    };
    for (char c : mode) {
        switch (c) {
            case 'x':
                if (rwa) bad_mode();
                rwa = true;
                f->created = f->writable = true;
                flags |= O_EXCL | O_CREAT;
                break;
            case 'r':
                if (rwa) bad_mode();
                rwa = true;
                f->readable = true;
                break;
            case 'w':
                if (rwa) bad_mode();
                rwa = true;
                f->writable = f->truncate = true;
                flags |= O_CREAT | O_TRUNC;
                break;
            case 'a':
                if (rwa) bad_mode();
                rwa = true;
                f->writable = f->appending = true;
                flags |= O_APPEND | O_CREAT;
                break;
            case 'b':
                break;
            case '+':
                if (plus) bad_mode();
                f->readable = f->writable = true;
                plus = true;
                break;
            default:
                f->has_stat = false;
                raise_new("ValueError", "invalid mode: " + cut_utf8(mode, 200));
        }
    }
    if (!rwa) bad_mode();
    flags |= f->readable && f->writable ? O_RDWR : f->readable ? O_RDONLY : O_WRONLY;
    flags |= O_CLOEXEC;                          // what an opener is given has it too (RL-862)
    bool fd_is_own = false;
    try {
        if (fd >= 0) {
            f->fd = fd;
            f->closefd = closefd;
        } else {
            f->closefd = true;
            if (!closefd) raise_new("ValueError", "Cannot use closefd=False with file name");
            if (opener == None()) {
                const std::string& name = octets(stringobj.get());
                int opened;
                for (;;) {
                    errno = 0;
                    opened = ::open(name.c_str(), flags, 0666);
                    if (opened >= 0 || errno != EINTR) break;
                    check_signals();
                }
                if (opened < 0) raise_errno(errno, nameobj);
                f->fd = opened;
            } else {
                Ref fdobj = invoke(opener, {nameobj, Obj::small(flags)});
                if (!is_int(fdobj.get())) {
                    fdobj = Ref{};               // "Py_DECREF(fdobj)" before the error is set
                    raise_new("TypeError", "expected integer from opener");
                }
                try {                            // "self->fd = PyLong_AsInt(fdobj); Py_DECREF(fdobj);": stored, then let go
                    f->fd = c_int(fdobj.get());
                } catch (const PyError& e) {
                    f->fd = -1;
                    fdobj = Ref{};
                    rethrow(e);
                }
                fdobj = Ref{};                   // right after the number is stored: before the stat, the name's store and a failure's close (RL-869)
                int got = f->fd;
                if (got < 0) raise_new("ValueError", "opener returned " + std::to_string(got));
            }
            fd_is_own = true;
            if (opener != None()) {              // _Py_set_inheritable(fd, 0, NULL): whatever the opener did, a child does not get it
                if (::ioctl(f->fd, FIOCLEX, nullptr) < 0) {
                    int err = errno;
                    if (err != ENOTTY && err != EACCES) raise_errno(err);
                    int fl = ::fcntl(f->fd, F_GETFD);
                    if (fl < 0) raise_errno(errno);
                    if (!(fl & FD_CLOEXEC) && ::fcntl(f->fd, F_SETFD, fl | FD_CLOEXEC) < 0) raise_errno(errno);
                }
            }
        }
        f->has_stat = false;
        struct stat st{};
        if (::fstat(f->fd, &st) < 0) {
            int err = errno;
            if (err == EBADF) raise_errno(err);   // other errors are tolerated (Issue #25717)
        } else {
            f->has_stat = true;
            f->st_mode = st.st_mode;
            f->st_size = st.st_size;
            f->st_blksize = st.st_blksize;
            if (S_ISDIR(st.st_mode)) raise_errno(EISDIR, nameobj);
        }
        setattr(self, BELLA_NAME("name"), nameobj);
        if (f->appending) Ref pos = portable_lseek(f, Obj{}, SEEK_END, true);   // "explicitly seek to the end of file"
    } catch (const PyError& first) {
        if (!fd_is_own) f->fd = -1;
        if (f->fd >= 0) {
            try {
                internal_close(f);
            } catch (const PyError& second) {    // _PyErr_ChainExceptions1: close()'s error, with the first as its context
                f->has_stat = false;
                set_exception_field(second.exc.get(), "__context__", first.exc.get());
                reraise_as_is(second.exc.get());
            }
        }
        f->has_stat = false;
        rethrow(first);
    }
}
Ref fio_init_slot(Obj self, Args a) {            // the clinic's parser: file, mode (a str, UTF-8, no NUL), closefd (a truth), opener
    Obj name, mode_obj = absent(), closefd_obj = absent(), opener = absent();
    if (a.nkw == 0 && a.npos >= 1 && a.npos <= 4) {
        name = a.pos(0);
        if (a.npos > 1) mode_obj = a.pos(1);
        if (a.npos > 2) closefd_obj = a.pos(2);
        if (a.npos > 3) opener = a.pos(3);
    }
    Ref got;
    if (name.is_unset()) {
        got = clinic_unpack("FileIO", {"file", "mode", "closefd", "opener"}, 0, 1, 4, a);
        auto& items = static_cast<List*>(got.get().object())->items;
        name = items[0];
        mode_obj = items[1];
        closefd_obj = items[2];
        opener = items[3];
    }
    std::string mode = "r";
    if (mode_obj != absent()) {
        if (!is_str(mode_obj))
            raise_new("TypeError", "FileIO() argument 'mode' must be str, not " + (mode_obj == None() ? std::string("None") : cut_utf8(type_of(mode_obj)->name, 50)));
        Ref encoded = str_utf8(mode_obj);        // PyUnicode_AsUTF8AndSize: a surrogate's error
        mode = octets(encoded.get());
        if (mode.find('\0') != std::string::npos) raise_new("ValueError", "embedded null character");
    }
    bool closefd = closefd_obj == absent() ? true : truth(closefd_obj);
    fio_init(self, name, mode, closefd, opener == absent() ? None() : opener);
    return none_ref();
}
Ref fio_close(Obj self, Args a) {
    no_arguments(a, "close");
    FileIOObject* f = fio(self);
    std::optional<PyError> failed;
    try {
        Ref res = io_close(self, Args{});        // _RawIOBase.close, which is _IOBase's
    } catch (const PyError& e) {
        failed.emplace(e);
    }
    if (!f->closefd) {
        f->fd = -1;
        if (failed) reraise_as_is(failed->exc.get());
        return none_ref();
    }
    if (f->finalizing) fileio_dealloc_warn(self, self);
    std::optional<PyError> second;
    try {
        internal_close(f);
    } catch (const PyError& e) {
        second.emplace(e);
    }
    if (second) {
        if (failed) set_exception_field(second->exc.get(), "__context__", failed->exc.get());
        reraise_as_is(second->exc.get());
    }
    if (failed) reraise_as_is(failed->exc.get());
    return none_ref();
}
Ref fio_fileno(Obj self, Args a) {
    noargs(a, "FileIO.fileno");
    if (fio(self)->fd < 0) err_closed();
    return int_from_i64(fio(self)->fd);
}
Ref fio_readable(Obj self, Args a) {
    noargs(a, "FileIO.readable");
    if (fio(self)->fd < 0) err_closed();
    return Ref::steal(boolean(fio(self)->readable));
}
Ref fio_writable(Obj self, Args a) {
    noargs(a, "FileIO.writable");
    if (fio(self)->fd < 0) err_closed();
    return Ref::steal(boolean(fio(self)->writable));
}
Ref fio_seekable(Obj self, Args a) {
    noargs(a, "FileIO.seekable");
    FileIOObject* f = fio(self);
    if (f->fd < 0) err_closed();
    if (f->seekable < 0) seek_fd(f, 0, SEEK_CUR);
    return Ref::steal(boolean(f->seekable == 1));
}
Ref fio_readinto(Obj self, Args a) {
    defining_class_args(a, "readinto", {""}, 1, 1);
    WritableHold hold{rw_buffer(a.pos(0), "readinto", "argument 1")};
    FileIOObject* f = fio(self);
    if (f->fd < 0) err_closed();
    if (!f->readable) unsupported("File not open for reading");
    std::string& target = bytes_data(hold.w.target.get());
    std::int64_t n = py_read(f->fd, target.data() + hold.w.first, hold.w.length);
    if (n < 0) {
        errno = EAGAIN;
        return none_ref();
    }
    return int_from_i64(n);
}
std::int64_t new_buffersize(std::int64_t currentsize) {
    std::int64_t addend = currentsize > LARGE_BUFFER_CUTOFF_SIZE ? currentsize >> 3 : 256 + currentsize;
    if (addend < SMALLCHUNK) addend = SMALLCHUNK;   // "Avoid tiny read() calls."
    return addend + currentsize;
}
Ref fio_readall_impl(FileIOObject* f) {
    if (f->fd < 0) err_closed();
    if (!f->readable) unsupported("File not open for reading");
    std::int64_t end = f->has_stat && f->st_size < READ_MAX ? f->st_size : -1;
    std::int64_t bufsize;
    if (end <= 0) {
        bufsize = SMALLCHUNK;
    } else {
        bufsize = end > READ_MAX - 1 ? READ_MAX : end + 1;
        if (bufsize > LARGE_BUFFER_CUTOFF_SIZE) {   // a file read from part way: no more than what is left
            off_t pos = ::lseek(f->fd, 0, SEEK_CUR);
            if (end >= pos && pos >= 0 && end - pos < READ_MAX - 1) bufsize = end - pos + 1;
        }
    }
    std::string buf;
    try {
        buf.resize(static_cast<std::size_t>(bufsize));
    } catch (const std::bad_alloc&) {
        raise_new("MemoryError", "");
    } catch (const std::length_error&) {
        raise_new("MemoryError", "");
    }
    std::int64_t bytes_read = 0;
    for (;;) {
        if (bytes_read >= bufsize) {
            bufsize = new_buffersize(bytes_read);
            if (bufsize <= 0) raise_new("OverflowError", "unbounded read returned more bytes than a Python bytes object can hold");
            if (static_cast<std::int64_t>(buf.size()) < bufsize) {
                try {
                    buf.resize(static_cast<std::size_t>(bufsize));
                } catch (const std::bad_alloc&) {
                    raise_new("MemoryError", "");
                }
            }
        }
        std::int64_t n = py_read(f->fd, buf.data() + bytes_read, bufsize - bytes_read);
        if (n == 0) break;
        if (n < 0) {                             // EAGAIN: what was read, or None
            if (bytes_read > 0) break;
            errno = EAGAIN;
            return none_ref();
        }
        bytes_read += n;
    }
    buf.resize(static_cast<std::size_t>(bytes_read));
    return bytes_new(buf);
}
Ref fio_readall(Obj self, Args a) {
    no_arguments(a, "readall");
    return fio_readall_impl(fio(self));
}
Ref fio_read(Obj self, Args a) {
    defining_class_args(a, "read", {""}, 0, 1);
    std::int64_t size = a.npos > 0 ? optional_ssize(a.pos(0), -1) : -1;
    FileIOObject* f = fio(self);
    if (f->fd < 0) err_closed();
    if (!f->readable) unsupported("File not open for reading");
    if (size < 0) return fio_readall_impl(f);
    if (size > READ_MAX) size = READ_MAX;
    std::unique_ptr<char[]> buf;
    try {
        buf = std::make_unique_for_overwrite<char[]>(static_cast<std::size_t>(size));
    } catch (const std::bad_alloc&) {
        raise_new("MemoryError", "");
    }
    std::int64_t n = py_read(f->fd, buf.get(), size);
    if (n < 0) {
        errno = EAGAIN;
        return none_ref();
    }
    return bytes_new(std::string_view(buf.get(), static_cast<std::size_t>(n)));
}
Ref fio_write(Obj self, Args a) {
    defining_class_args(a, "write", {""}, 1, 1);
    ReadBuffer b(a.pos(0));
    FileIOObject* f = fio(self);
    if (f->fd < 0) err_closed();
    if (!f->writable) unsupported("File not open for writing");
    std::int64_t n = py_write(f->fd, b.data.data(), static_cast<std::int64_t>(b.data.size()));
    if (n < 0) {
        errno = EAGAIN;                          // what a buffered writer reads after the call (RL-751)
        return none_ref();
    }
    return int_from_i64(n);
}
Ref fio_seek(Obj self, Args a) {
    clinic(a, "seek", "FileIO.seek", 1, 2);
    int whence = a.npos > 1 ? c_int(a.pos(1)) : 0;
    FileIOObject* f = fio(self);
    if (f->fd < 0) err_closed();
    return portable_lseek(f, a.pos(0), whence, false);
}
Ref fio_tell(Obj self, Args a) {
    noargs(a, "FileIO.tell");
    FileIOObject* f = fio(self);
    if (f->fd < 0) err_closed();
    return portable_lseek(f, Obj{}, SEEK_CUR, false);
}
Ref fio_truncate(Obj self, Args a) {
    defining_class_args(a, "truncate", {""}, 0, 1);
    FileIOObject* f = fio(self);
    if (f->fd < 0) err_closed();
    if (!f->writable) unsupported("File not open for writing");
    Ref posobj = a.npos > 0 && a.pos(0) != None() ? Ref::share(a.pos(0)) : portable_lseek(f, Obj{}, SEEK_CUR, false);
    std::int64_t pos = c_long(posobj.get());
    if (::ftruncate(f->fd, static_cast<off_t>(pos)) != 0) raise_errno(errno);
    f->has_stat = false;                         // the size at open no longer holds
    return posobj;
}
Ref fio_isatty_impl(FileIOObject* f) {
    if (f->fd < 0) err_closed();
    return Ref::steal(boolean(::isatty(f->fd) != 0));
}
Ref fio_isatty(Obj self, Args a) {
    noargs(a, "FileIO.isatty");
    return fio_isatty_impl(fio(self));
}
Ref fio_isatty_open_only(Obj self, Args a) {     // a TTY is a character device: the open's stat may answer first
    noargs(a, "FileIO._isatty_open_only");
    FileIOObject* f = fio(self);
    if (f->has_stat && !S_ISCHR(f->st_mode)) return Ref::steal(boolean(false));
    return fio_isatty_impl(f);
}
Ref fio_dealloc_warn_m(Obj self, Args a) {
    onearg(a, "FileIO._dealloc_warn");
    fileio_dealloc_warn(self, a.pos(0));
    return none_ref();
}
Ref fio_getstate(Obj self, Args a) {             // _PyIOBase_cannot_pickle
    noargs(a, "FileIO.__getstate__");
    raise_new("TypeError", "cannot pickle '" + cut_utf8(short_type_name(self), 100) + "' instances");
}
struct ReprGuard {                               // Py_ReprEnter ... Py_ReprLeave
    Obj self;
    ~ReprGuard() { repr_leave(self); }
};
Ref fio_repr(Obj self, Args a) {                 // fileio_repr, as the slot wrapper __repr__
    if (a.nkw != 0) raise_new("TypeError", "wrapper __repr__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    FileIOObject* f = fio(self);
    std::string type_name = cut_utf8(type_of(self)->name, 100);
    if (f->fd < 0) return str_new("<" + type_name + " [closed]>");
    Ref nameobj = optional_getattr(self, BELLA_NAME("name"));
    std::string tail = std::string(" mode='") + mode_string(f) + "' closefd=" + (f->closefd ? "True" : "False") + ">";
    if (nameobj.get().is_unset()) return str_new("<" + type_name + " fd=" + std::to_string(f->fd) + tail);
    if (repr_enter(self) > 0) raise_new("RuntimeError", "reentrant call inside " + type_name + ".__repr__");
    ReprGuard guard{self};
    Ref shown = repr_of(nameobj.get());
    return str_new("<" + type_name + " name=" + name_arg(shown.get())->text + tail);
}
Ref fio_closed_get(Obj self) { return Ref::steal(boolean(fio(self)->fd < 0)); }
Ref fio_closefd_get(Obj self) { return Ref::steal(boolean(fio(self)->closefd)); }
Ref fio_mode_get(Obj self) { return str_new(mode_string(fio(self))); }
Ref fio_blksize_get(Obj self) {
    const FileIOObject* f = fio(self);
    return int_from_i64(f->has_stat && f->st_blksize > 1 ? f->st_blksize : DEFAULT_BUFFER_SIZE);
}
Ref fio_finalizing_get(Obj self) { return Ref::steal(boolean(fio(self)->finalizing)); }
void fio_finalizing_set(Obj self, Obj value) {   // a Py_T_BOOL member: True and False alone, never deleted
    if (value.is_unset()) raise_new("TypeError", "can't delete numeric/char attribute");
    if (value != Obj::of(TRUE) && value != Obj::of(FALSE)) raise_new("TypeError", "attribute value type must be bool");
    fio(self)->finalizing = value == Obj::of(TRUE);
}

// ---- BufferedReader, BufferedWriter, BufferedRandom (bufferedio.c): one state, the C's `buffered` struct ----

BufferedObject* bf(Obj self) { return static_cast<BufferedObject*>(self.object()); }
const Str* raw_name() { return BELLA_NAME("raw"); }
// self->raw: a hidden field of the type (RefClass hidden), let go of between the weak references and the dict, as
// buffered_dealloc does; Unset when never set or detached
Obj raw_of(BufferedObject* b) { return b->state(raw_name()); }
void set_raw(BufferedObject* b, Obj raw) {       // Py_XSETREF: the new one stored, then the old let go
    incref(raw);
    decref(std::exchange(b->state(raw_name()), raw));
}
// the nearest of the three in the class's MRO: whose methods these are (a method of one is only reached on its objects)
ClassObject* buffered_type(const ClassObject* c) {
    const Types& t = types();
    for (ClassObject* k : c->mro)
        if (k == t.buffered_reader_ || k == t.buffered_writer_ || k == t.buffered_random_) return k;
    return t.buffered_reader_;
}
std::string bf_qualname(Obj self, const char* method) {
    const ClassObject* k = buffered_type(type_of(self));
    return k->name.substr(4) + "." + method;
}

[[noreturn]] void bf_not_ok(const BufferedObject* b) {   // CHECK_INITIALIZED's error
    if (b->detached) raise_new("ValueError", "raw stream has been detached");
    raise_new("ValueError", "I/O operation on uninitialized object");
}
void bf_check_initialized(const BufferedObject* b) {
    if (b->ok <= 0) bf_not_ok(b);
}
bool bf_raw_closed(BufferedObject* b) {          // buffered_closed: the raw stream's `closed`
    bf_check_initialized(b);
    Ref res = getattr(raw_of(b), BELLA_NAME("closed"));
    return truth(res.get());
}
bool bf_is_closed(BufferedObject* b) {           // IS_CLOSED
    if (b->buffer.is_unset()) return true;
    if (b->fast_closed_checks) return fio(raw_of(b))->fd < 0;   // _PyFileIO_closed
    return bf_raw_closed(b);
}
bool valid_read(const BufferedObject* b) { return b->readable && b->read_end != -1; }
bool valid_write(const BufferedObject* b) { return b->writable && b->write_end != -1; }
std::int64_t readahead(const BufferedObject* b) { return b->readable && valid_read(b) ? b->read_end - b->pos : 0; }
std::int64_t raw_offset(const BufferedObject* b) { return (valid_read(b) || valid_write(b)) && b->raw_pos >= 0 ? b->raw_pos - b->pos : 0; }
void adjust_position(BufferedObject* b, std::int64_t to) {
    b->pos = to;
    if (valid_read(b) && b->read_end < b->pos) b->read_end = b->pos;
}
std::int64_t minus_last_block(const BufferedObject* b, std::int64_t size) {
    return b->buffer_mask ? (size & ~b->buffer_mask) : b->buffer_size * (size / b->buffer_size);
}
void bf_check_closed(BufferedObject* b, const char* message) {   // CHECK_CLOSED: closed, and nothing read ahead
    if (bf_is_closed(b) && readahead(b) == 0) raise_new("ValueError", message);
}
char* bf_data(BufferedObject* b) { return bytes_data(b->buffer).data(); }
void reader_reset_buf(BufferedObject* b) { b->read_end = -1; }
void writer_reset_buf(BufferedObject* b) {
    b->write_pos = 0;
    b->write_end = -1;
}

// ENTER_BUFFERED and LEAVE_BUFFERED. One thread: the lock is only ever held by this one, so a call while it is held is a
// reentrant call, refused with the object's repr
struct Locked {
    Obj self;
    BufferedObject* b;
    bool held = false;
    explicit Locked(Obj s) : self(s), b(bf(s)) { enter(); }
    void enter() {
        if (b->busy) {
            Ref shown = repr_of(self);
            raise_new("RuntimeError", "reentrant call inside " + name_arg(shown.get())->text);
        }
        b->busy = true;
        held = true;
    }
    void leave() {
        b->busy = false;
        held = false;
    }
    ~Locked() {
        if (held) b->busy = false;
    }
};

// PyNumber_AsOff_t(v, PyExc_ValueError) and PyNumber_AsSsize_t(v, PyExc_ValueError): __index__, then the C type's range
std::int64_t off_t_of(Obj v) {
    Ref i = int_index_of(v);
    std::int64_t out = 0;
    if (!int_fits_i64(i.get(), out)) raise_new("ValueError", "cannot fit '" + type_of(v)->name + "' into an offset-sized integer");
    return out;
}
// _PyNumber_Index and PyLong_AsSsize_t: the clinic's Py_ssize_t converter
std::int64_t ssize_index(Obj v) {
    Ref i = int_index_of(v);
    std::int64_t out = 0;
    if (!int_fits_i64(i.get(), out)) raise_new("OverflowError", "Python int too large to convert to C ssize_t");
    return out;
}
std::int64_t raw_tell(BufferedObject* b, bool probe = false) {   // _buffered_raw_tell
    Obj raw = raw_of(b);
    Ref method = getattr(raw, BELLA_NAME("tell"));
    // Even an exact FileIO may have an instance attribute named tell. Only its
    // own bound method reaches lseek here, with the same seekable update.
    if (probe && is_kind(method.get(), Kind::Builtin)) {
        auto* m = static_cast<Builtin*>(method.get().object());
        if (m->fn == fio_tell && m->self == raw && type_of(raw) == types().file_io_ && fio(raw)->fd >= 0) {
            off_t pos = seek_fd(fio(raw), 0, SEEK_CUR);
            if (pos >= 0) b->abs_pos = pos;
            return pos;
        }
    }
    Ref res = invoke(method.get(), {});
    method = Ref{};
    std::int64_t n = off_t_of(res.get());
    res = Ref{};
    if (n < 0) raise_new("OSError", "Raw stream returned invalid position " + std::to_string(n));
    b->abs_pos = n;
    return n;
}
std::int64_t raw_tell_cached(BufferedObject* b) { return b->abs_pos != -1 ? b->abs_pos : raw_tell(b); }   // RAW_TELL
std::int64_t raw_seek(BufferedObject* b, std::int64_t target, int whence) {   // _buffered_raw_seek
    Ref posobj = int_from_i64(target), whenceobj = int_from_i64(whence);
    Ref res = call_method(raw_of(b), BELLA_NAME("seek"), {posobj.get(), whenceobj.get()});
    posobj = Ref{};
    whenceobj = Ref{};
    std::int64_t n = off_t_of(res.get());
    res = Ref{};
    if (n < 0) raise_new("OSError", "Raw stream returned invalid position " + std::to_string(n));
    b->abs_pos = n;
    return n;
}
void buffered_init(BufferedObject* b) {          // _buffered_init
    if (b->buffer_size <= 0) raise_new("ValueError", "buffer size must be strictly positive");
    Ref buffer;
    try {
        buffer = own(new BytesObject(Kind::ByteArray, std::string(static_cast<std::size_t>(b->buffer_size), '\0')));
    } catch (const std::bad_alloc&) {
        raise_new("MemoryError", "");
    } catch (const std::length_error&) {
        raise_new("MemoryError", "");
    }
    decref(std::exchange(b->buffer, buffer.release()));
    b->busy = false;
    std::int64_t n = b->buffer_size - 1;         // whether buffer_size is a power of 2
    while (n & 1) n >>= 1;
    b->buffer_mask = n == 0 ? b->buffer_size - 1 : 0;
    try {
        raw_tell(b, true);
    } catch (const PyError&) {                   // PyErr_Clear
    }
}

int blocked_errno = 0;                           // the C's errno where a raw write would have blocked: _set_BlockingIOError's
[[noreturn]] void set_blocking_error(const char* message, std::int64_t written) {   // _set_BlockingIOError
    Ref number = int_from_i64(blocked_errno), text = str_new(message), count = int_from_i64(written);
    Ref err = invoke(Obj::of(exception_class("BlockingIOError")), {number.get(), text.get(), count.get()});
    raise(err.get());
}
// _PyErr_FormatFromCause(PyExc_OSError, message): the pending error the new one's cause and context
[[noreturn]] void raise_from_cause(const char* message, const PyError& cause) {
    Ref text = str_new(message);
    Ref exc = invoke(Obj::of(exception_class("OSError")), {text.get()});
    set_exception_field(exc.get(), "__cause__", cause.exc.get());
    set_exception_field(exc.get(), "__suppress_context__", boolean(true));
    set_exception_field(exc.get(), "__context__", cause.exc.get());
    reraise_as_is(exc.get());
}
// _bufferedreader_raw_read: raw.readinto() of a writable view of `len` octets at `start` of `data` (the buffer, the caller's
// bytearray, or what read() or read1() returns the octets of); -2 when it would block (None). The view is of the octets
// themselves, of no object's (PyMemoryView_FromBuffer): one the raw stream keeps goes on aliasing them (RL-991, RL-993). Where
// they are what read() or read1() returns (`result`), CPython's view is of the bytes it returns; a raw stream that keeps it stops
std::int64_t raw_read(BufferedObject* b, Obj data, std::int64_t start, std::int64_t len, bool result = false) {
    Obj args[] = {data, Obj::small(start), Obj::small(len), boolean(false)};
    Ref memobj = i_view_of_memory(Obj{}, Args{args, 4});
    std::uint32_t held = memobj.get().object()->refs;
    Ref res;
    for (;;) {                                   // "We then retry reading, ignoring the signal if no handler has raised" (RL-656)
        try {
            res = call_method(raw_of(b), BELLA_NAME("readinto"), {memobj.get()});
            break;
        } catch (const PyError& e) {
            if (!trap_eintr(e)) rethrow(e);
        }
    }
    if (result && memobj.get().object()->refs > held + (res.get() == memobj.get() ? 1 : 0))
        throw NotImplemented("a raw stream that keeps the memoryview a buffered read() or read1() handed its readinto() (CPython's view is "
                             "of the memory of the bytes it returns)");
    memobj = Ref{};
    if (res.get() == None()) return -2;
    std::int64_t n = 0;
    try {
        n = index_value(res.get(), "ValueError");   // PyNumber_AsSsize_t(res, PyExc_ValueError)
    } catch (const PyError& e) {
        res = Ref{};
        raise_from_cause("raw readinto() failed", e);
    }
    res = Ref{};
    if (n < 0 || n > len)
        raise_new("OSError", "raw readinto() returned invalid length " + std::to_string(n) + " (should have been between 0 and " +
                                 std::to_string(len) + ")");
    if (n > 0 && b->abs_pos != -1) b->abs_pos += n;
    return n;
}
std::int64_t fill_buffer(BufferedObject* b) {    // _bufferedreader_fill_buffer
    std::int64_t start = valid_read(b) ? b->read_end : 0;
    std::int64_t len = b->buffer_size - start;
    std::int64_t n = raw_read(b, b->buffer, start, len);
    if (n <= 0) return n;
    b->read_end = start + n;
    b->raw_pos = start + n;
    return n;
}
// _bufferedwriter_raw_write: raw.write() of a read-only view of `len` octets at `start` of `data`; -2 when it would block (None),
// the errno after the call kept for the BlockingIOError (RL-751)
std::int64_t raw_write(BufferedObject* b, Obj data, std::int64_t start, std::int64_t len) {
    Obj args[] = {data, Obj::small(start), Obj::small(len), boolean(true)};
    Ref memobj = i_view_of_memory(Obj{}, Args{args, 4});
    Ref res;
    int errnum = 0;
    for (;;) {
        try {
            errno = 0;
            res = call_method(raw_of(b), BELLA_NAME("write"), {memobj.get()});
            errnum = errno;
            blocked_errno = errnum;              // "errnum = errno" whatever the write gave (RL-1184)
            break;
        } catch (const PyError& e) {
            blocked_errno = errno;               // the errno the failed write left, before anything reads the error
            if (!trap_eintr(e)) rethrow(e);
        }
    }
    memobj = Ref{};
    if (res.get() == None()) {
        blocked_errno = errnum;                  // "Being paranoid we reset errno in case it is changed by code triggered by a decref"
        return -2;
    }
    std::int64_t n = -1;
    try {
        n = index_value(res.get(), "ValueError");
    } catch (const PyError&) {                   // n is -1: the error below replaces it, with no context (RL-655's sweep)
        n = -1;
    }
    res = Ref{};
    if (n < 0 || n > len)
        raise_new("OSError", "raw write() returned invalid length " + std::to_string(n) + " (should have been between 0 and " +
                                 std::to_string(len) + ")");
    if (n > 0 && b->abs_pos != -1) b->abs_pos += n;
    return n;
}
void flush_unlocked(BufferedObject* b) {         // _bufferedwriter_flush_unlocked
    if (valid_write(b) && b->write_pos != b->write_end) {
        std::int64_t rewind = raw_offset(b) + (b->pos - b->write_pos);
        if (rewind != 0) {
            raw_seek(b, -rewind, 1);
            b->raw_pos -= rewind;
        }
        while (b->write_pos < b->write_end) {
            std::int64_t n = raw_write(b, b->buffer, b->write_pos, b->write_end - b->write_pos);
            if (n == -2) set_blocking_error("write could not complete without blocking", 0);
            b->write_pos += n;
            b->raw_pos = b->write_pos;
            check_signals();                     // a partial write a signal interrupted: its handlers before blocking again
        }
    }
    writer_reset_buf(b);                         // so that RAW_OFFSET is 0 after a flush (bpo-32228)
}
void flush_and_rewind_unlocked(BufferedObject* b) {   // buffered_flush_and_rewind_unlocked
    flush_unlocked(b);
    if (b->readable) {                           // the raw stream back at the logical position
        try {
            raw_seek(b, -raw_offset(b), 1);
        } catch (const PyError& e) {
            reader_reset_buf(b);
            rethrow(e);
        }
        reader_reset_buf(b);
    }
}
Ref read_fast(BufferedObject* b, std::int64_t n) {   // _bufferedreader_read_fast: None when not all of it is buffered
    if (n <= readahead(b)) {
        Ref res = bytes_new(std::string_view(bf_data(b) + b->pos, static_cast<std::size_t>(n)));
        b->pos += n;
        return res;
    }
    return none_ref();
}
Ref new_bytearray_of(std::int64_t n) {           // what a PyBytesWriter's memory is here: a bytearray read into, then copied out
    try {
        return own(new BytesObject(Kind::ByteArray, std::string(static_cast<std::size_t>(n), '\0')));
    } catch (const std::bad_alloc&) {
        raise_new("MemoryError", "");
    } catch (const std::length_error&) {
        raise_new("MemoryError", "");
    }
}
Ref bytes_of_prefix(Obj bytearray, std::int64_t n) {
    return bytes_new(std::string_view(bytes_data(bytearray).data(), static_cast<std::size_t>(n)));
}
Ref read_generic(BufferedObject* b, std::int64_t n) {   // _bufferedreader_read_generic
    std::int64_t current_size = readahead(b);
    if (n <= current_size) return read_fast(b, n);
    Ref out = new_bytearray_of(n);
    char* o = bytes_data(out.get()).data();
    std::int64_t remaining = n, written = 0;
    if (current_size > 0) {
        std::memcpy(o, bf_data(b) + b->pos, static_cast<std::size_t>(current_size));
        remaining -= current_size;
        written += current_size;
        b->pos += current_size;
    }
    if (b->writable) flush_and_rewind_unlocked(b);
    reader_reset_buf(b);
    while (remaining > 0) {                      // whole blocks into the result, the last one into the buffer
        std::int64_t r = minus_last_block(b, remaining);
        if (r == 0) break;
        r = raw_read(b, out.get(), written, r, true);
        if (r == 0 || r == -2) {                 // EOF, or it would block
            if (r == 0 || written > 0) return bytes_of_prefix(out.get(), written);
            return none_ref();
        }
        remaining -= r;
        written += r;
    }
    b->pos = 0;
    b->raw_pos = 0;
    b->read_end = 0;
    while (remaining > 0 && b->read_end < b->buffer_size) {   // no read past what was asked (issue #9550)
        std::int64_t r = fill_buffer(b);
        if (r == 0 || r == -2) {
            if (r == 0 || written > 0) return bytes_of_prefix(out.get(), written);
            return none_ref();
        }
        o = bytes_data(out.get()).data();
        if (remaining > r) {
            std::memcpy(o + written, bf_data(b) + b->pos, static_cast<std::size_t>(r));
            written += r;
            b->pos += r;
            remaining -= r;
        } else if (remaining > 0) {
            std::memcpy(o + written, bf_data(b) + b->pos, static_cast<std::size_t>(remaining));
            written += remaining;
            b->pos += remaining;
            remaining = 0;
        }
        if (remaining == 0) break;
    }
    return bytes_of_prefix(out.get(), written);
}
Ref read_all(BufferedObject* b) {                // _bufferedreader_read_all
    std::int64_t current_size = readahead(b);
    Ref data;
    if (current_size) {
        data = bytes_new(std::string_view(bf_data(b) + b->pos, static_cast<std::size_t>(current_size)));
        b->pos += current_size;
    }
    if (b->writable) flush_and_rewind_unlocked(b);   // past the buffer's bounds
    reader_reset_buf(b);
    Ref readall = optional_getattr(raw_of(b), BELLA_NAME("readall"));
    if (!readall.get().is_unset()) {
        Ref tmp = invoke(readall.get(), {});
        readall = Ref{};
        if (tmp.get() != None() && !is_bytes(tmp.get())) raise_new("TypeError", "readall() should return bytes");
        if (current_size == 0) return tmp;
        if (tmp.get() != None()) return bytes_new(octets(data.get()) + octets(tmp.get()));   // PyBytes_Concat
        return data;
    }
    std::vector<Ref> chunks;
    std::int64_t total = 0;
    for (;;) {
        if (!data.get().is_unset()) {
            total += static_cast<std::int64_t>(octets(data.get()).size());
            chunks.push_back(std::move(data));
        }
        data = call_method(raw_of(b), BELLA_NAME("read"));   // until EOF, or until read() would block
        if (data.get() != None() && !is_bytes(data.get())) raise_new("TypeError", "read() should return bytes");
        if (data.get() == None() || octets(data.get()).empty()) {
            if (current_size == 0) return data;
            std::string joined;
            joined.reserve(static_cast<std::size_t>(total));
            for (const Ref& c : chunks) joined += octets(c.get());
            return bytes_new(joined);
        }
        current_size += static_cast<std::int64_t>(octets(data.get()).size());
        if (b->abs_pos != -1) b->abs_pos += static_cast<std::int64_t>(octets(data.get()).size());
    }
}
Ref peek_unlocked(BufferedObject* b) {           // _bufferedreader_peek_unlocked: what is read ahead, or a full buffer
    std::int64_t have = readahead(b);
    if (have > 0) return bytes_new(std::string_view(bf_data(b) + b->pos, static_cast<std::size_t>(have)));
    reader_reset_buf(b);
    std::int64_t r = fill_buffer(b);
    if (r == -2) r = 0;
    b->pos = 0;
    return bytes_new(std::string_view(bf_data(b), static_cast<std::size_t>(r)));
}
Ref buffered_readline(Obj self, std::int64_t limit) {   // _buffered_readline
    BufferedObject* b = bf(self);
    bf_check_closed(b, "readline of closed file");
    std::int64_t n = readahead(b);               // a line in the buffer first, unlocked
    if (limit >= 0 && n > limit) n = limit;
    const char* start = bf_data(b) + b->pos;
    if (const void* s = std::memchr(start, '\n', static_cast<std::size_t>(n)); s != nullptr) {
        std::int64_t len = static_cast<const char*>(s) - start + 1;
        Ref res = bytes_new(std::string_view(start, static_cast<std::size_t>(len)));
        b->pos += len;
        return res;
    }
    if (n == limit) {
        Ref res = bytes_new(std::string_view(start, static_cast<std::size_t>(n)));
        b->pos += n;
        return res;
    }
    Locked lock(self);
    std::vector<Ref> chunks;
    if (n > 0) {
        chunks.push_back(bytes_new(std::string_view(bf_data(b) + b->pos, static_cast<std::size_t>(n))));
        b->pos += n;
        if (limit >= 0) limit -= n;
    }
    if (b->writable) flush_and_rewind_unlocked(b);
    Ref res;
    for (;;) {
        reader_reset_buf(b);
        n = fill_buffer(b);
        if (n <= 0) break;                       // -1 raised already
        if (limit >= 0 && n > limit) n = limit;
        const char* begin = bf_data(b);
        const void* nl = std::memchr(begin, '\n', static_cast<std::size_t>(n));
        if (nl != nullptr) {
            std::int64_t len = static_cast<const char*>(nl) - begin + 1;
            res = bytes_new(std::string_view(begin, static_cast<std::size_t>(len)));
            b->pos = len;
            break;
        }
        res = bytes_new(std::string_view(begin, static_cast<std::size_t>(n)));
        if (n == limit) {
            b->pos = n;
            break;
        }
        chunks.push_back(std::move(res));
        if (limit >= 0) limit -= n;
    }
    if (!res.get().is_unset()) chunks.push_back(std::move(res));
    std::string joined;
    for (const Ref& c : chunks) joined += octets(c.get());
    return bytes_new(joined);
}
Ref readinto_buffered(Obj self, Obj value, const char* method, bool readinto1) {   // _buffered_readinto_generic
    WritableHold hold{rw_buffer(value, method)};
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    bf_check_closed(b, "readinto of closed file");
    Obj target = hold.w.target.get();
    std::int64_t first = hold.w.first, length = hold.w.length;
    std::int64_t written = 0;
    std::int64_t n = readahead(b);
    if (n > 0) {
        char* to = bytes_data(target).data() + first;
        if (n >= length) {
            std::memcpy(to, bf_data(b) + b->pos, static_cast<std::size_t>(length));
            b->pos += length;
            return int_from_i64(length);
        }
        std::memcpy(to, bf_data(b) + b->pos, static_cast<std::size_t>(n));
        b->pos += n;
        written = n;
    }
    Locked lock(self);
    if (b->writable) flush_and_rewind_unlocked(b);
    reader_reset_buf(b);
    b->pos = 0;
    for (std::int64_t remaining = length - written; remaining > 0; written += n, remaining -= n) {
        if (remaining > b->buffer_size) {        // more than the buffer holds: straight into the caller's buffer
            n = raw_read(b, target, first + written, remaining);
        } else if (!(readinto1 && written)) {    // readinto1 fills the buffer only while it has nothing to return
            n = fill_buffer(b);
            if (n > 0) {
                if (n > remaining) n = remaining;
                std::memcpy(bytes_data(target).data() + first + written, bf_data(b) + b->pos, static_cast<std::size_t>(n));
                b->pos += n;
                continue;
            }
        } else {
            n = 0;
        }
        if (n == 0 || (n == -2 && written > 0)) break;
        if (n == -2) return none_ref();
        if (readinto1) {                         // one read at most
            written += n;
            break;
        }
    }
    return int_from_i64(written);
}

// what write() hands its raw stream when it writes the caller's octets themselves: the object they are in, and where
struct WriteSource {
    Ref data;
    std::int64_t first = 0;
};
WriteSource write_source(Obj value, std::string_view octets_of) {
    if (is_bytes(value) || is_kind(value, Kind::ByteArray)) return {Ref::share(value), 0};
    if (is_memoryview(value)) {
        Obj args[] = {value, boolean(false)};
        Ref found = i_view_target(Obj{}, Args{args, 2});
        if (found.get() != None()) {
            auto& items = static_cast<Tuple*>(found.get().object())->items;
            return {Ref::share(items[0]), index_value(items[1])};
        }
    }
    return {bytes_new(octets_of), 0};
}

// ---- the methods ----

Ref bf_dealloc_warn_impl(BufferedObject* b, Obj source) {
    Obj raw = raw_of(b);
    if (b->ok && !raw.is_unset()) {
        try {
            Ref r = call_method(raw, BELLA_NAME("_dealloc_warn"), {source});
        } catch (const PyError&) {               // PyErr_Clear
        }
    }
    return none_ref();
}
Ref bf_dealloc_warn(Obj self, Args a) {
    onearg(a, bf_qualname(self, "_dealloc_warn"));
    return bf_dealloc_warn_impl(bf(self), a.pos(0));
}
Ref bf_simple_flush(Obj self, Args a) {          // the reader's flush: the raw stream's
    noargs(a, bf_qualname(self, "flush"));
    bf_check_initialized(bf(self));
    return call_method(raw_of(bf(self)), BELLA_NAME("flush"));
}
Ref bf_closed_get(Obj self) {
    bf_check_initialized(bf(self));
    return getattr(raw_of(bf(self)), BELLA_NAME("closed"));
}
Ref bf_close(Obj self, Args a) {
    noargs(a, bf_qualname(self, "close"));
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    Locked lock(self);
    if (bf_is_closed(b)) return none_ref();      // gh-138720: IS_CLOSED, as flush's CHECK_CLOSED
    if (b->finalizing) bf_dealloc_warn_impl(b, self);
    lock.leave();                                // flush() will most probably take the lock again
    std::optional<PyError> failed;
    try {
        Ref r = call_method(self, BELLA_NAME("flush"));   // _PyFile_Flush
    } catch (const PyError& e) {
        failed.emplace(e);
    }
    lock.enter();
    std::optional<PyError> second;
    Ref res;
    try {
        res = call_method(raw_of(b), BELLA_NAME("close"));
    } catch (const PyError& e) {
        second.emplace(e);
    }
    decref(std::exchange(b->buffer, Obj{}));     // freed whatever the raw close did
    if (failed) {                                // _PyErr_ChainExceptions1, then Py_CLEAR(res): still under the lock (a38)
        if (second) set_exception_field(second->exc.get(), "__context__", failed->exc.get());
        res = Ref{};
    }
    b->read_end = 0;
    b->pos = 0;
    lock.leave();
    if (second) reraise_as_is(second->exc.get());
    if (failed) reraise_as_is(failed->exc.get());
    return res;
}
Ref bf_detach(Obj self, Args a) {
    noargs(a, bf_qualname(self, "detach"));
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    Ref r = call_method(self, BELLA_NAME("flush"));   // _PyFile_Flush
    r = Ref{};
    Ref raw = Ref::steal(std::exchange(b->state(raw_name()), Obj{}));
    b->detached = true;
    b->ok = 0;
    return raw;
}
Ref bf_forward(Obj self, Args a, const char* method) {   // the inquiries: the raw stream's answer
    noargs(a, bf_qualname(self, method));
    bf_check_initialized(bf(self));
    return call_method(raw_of(bf(self)), intern(method));
}
Ref bf_seekable(Obj self, Args a) { return bf_forward(self, a, "seekable"); }
Ref bf_readable(Obj self, Args a) { return bf_forward(self, a, "readable"); }
Ref bf_writable(Obj self, Args a) { return bf_forward(self, a, "writable"); }
Ref bf_fileno(Obj self, Args a) { return bf_forward(self, a, "fileno"); }
Ref bf_isatty(Obj self, Args a) { return bf_forward(self, a, "isatty"); }
Ref bf_name_get(Obj self) {
    bf_check_initialized(bf(self));
    return getattr(raw_of(bf(self)), BELLA_NAME("name"));
}
Ref bf_mode_get(Obj self) {
    bf_check_initialized(bf(self));
    return getattr(raw_of(bf(self)), BELLA_NAME("mode"));
}
Ref bf_flush(Obj self, Args a) {                 // the writer's and the random's
    noargs(a, bf_qualname(self, "flush"));
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    bf_check_closed(b, "flush of closed file");
    Locked lock(self);
    flush_and_rewind_unlocked(b);
    return none_ref();
}
Ref bf_peek(Obj self, Args a) {
    clinic(a, "peek", bf_qualname(self, "peek"), 0, 1);
    if (a.npos > 0) ssize_index(a.pos(0));       // the size is converted, and not used
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    bf_check_closed(b, "peek of closed file");
    Locked lock(self);
    if (b->writable) flush_and_rewind_unlocked(b);
    return peek_unlocked(b);
}
Ref bf_read(Obj self, Args a) {
    clinic(a, "read", bf_qualname(self, "read"), 0, 1);
    std::int64_t n = a.npos > 0 ? optional_ssize(a.pos(0), -1) : -1;
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    if (n < -1) raise_new("ValueError", "read length must be non-negative or -1");
    bf_check_closed(b, "read of closed file");
    if (n == -1) {                               // until the end of the stream
        Locked lock(self);
        return read_all(b);
    }
    Ref res = read_fast(b, n);
    if (res.get() != None()) return res;
    res = Ref{};
    Locked lock(self);
    return read_generic(b, n);
}
Ref bf_read1(Obj self, Args a) {
    clinic(a, "read1", bf_qualname(self, "read1"), 0, 1);
    std::int64_t n = a.npos > 0 ? ssize_index(a.pos(0)) : -1;
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    if (n < 0) n = b->buffer_size;
    bf_check_closed(b, "read of closed file");
    if (n == 0) return bytes_new("");
    std::int64_t have = readahead(b);            // what is buffered, or one raw read
    if (have > 0) return read_fast(b, std::min(have, n));
    Locked lock(self);
    if (b->writable) flush_and_rewind_unlocked(b);
    reader_reset_buf(b);
    Ref out = new_bytearray_of(n);
    std::int64_t r = raw_read(b, out.get(), 0, n, true);
    lock.leave();
    if (r == -2) r = 0;
    return bytes_of_prefix(out.get(), r);
}
Ref bf_readinto(Obj self, Args a) {
    onearg(a, bf_qualname(self, "readinto"));
    return readinto_buffered(self, a.pos(0), "readinto", false);
}
Ref bf_readinto1(Obj self, Args a) {
    onearg(a, bf_qualname(self, "readinto1"));
    return readinto_buffered(self, a.pos(0), "readinto1", true);
}
Ref bf_readline(Obj self, Args a) {
    clinic(a, "readline", bf_qualname(self, "readline"), 0, 1);
    std::int64_t size = a.npos > 0 ? optional_ssize(a.pos(0), -1) : -1;
    bf_check_initialized(bf(self));
    return buffered_readline(self, size);
}
Ref bf_tell(Obj self, Args a) {
    noargs(a, bf_qualname(self, "tell"));
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    std::int64_t pos = raw_tell(b) - raw_offset(b);
    if (pos < 0) pos = 0;                        // GH-95782
    return int_from_i64(pos);
}
Ref bf_seek(Obj self, Args a) {
    clinic(a, "seek", bf_qualname(self, "seek"), 1, 2);
    int whence = a.npos > 1 ? c_int(a.pos(1)) : 0;
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    if ((whence < 0 || whence > 2) && whence != SEEK_HOLE && whence != SEEK_DATA)
        raise_new("ValueError", "whence value " + std::to_string(whence) + " unsupported");
    bf_check_closed(b, "seek of closed file");
    check_ability(raw_of(b), BELLA_NAME("seekable"), "File or stream is not seekable.");
    std::int64_t target = off_t_of(a.pos(0));
    if ((whence == 0 || whence == 1) && b->readable) {   // inside the buffer: no lock, no raw seek
        std::int64_t current = raw_tell_cached(b), avail = readahead(b);
        if (avail > 0) {
            std::int64_t offset = whence == 0 ? target - (current - raw_offset(b)) : target;
            if (offset >= -b->pos && offset <= avail) {
                b->pos += offset;
                std::int64_t at = current - avail + offset;
                return int_from_i64(at < 0 ? 0 : at);   // GH-95782
            }
        }
    }
    Locked lock(self);
    if (b->writable) flush_unlocked(b);
    if (whence == 1) target -= raw_offset(b);
    std::int64_t n = raw_seek(b, target, whence);
    b->raw_pos = -1;
    Ref res = int_from_i64(n);
    if (b->readable) reader_reset_buf(b);
    return res;
}
Ref bf_truncate(Obj self, Args a) {
    defining_class_args(a, "truncate", {""}, 0, 1);
    Obj pos = a.npos > 0 ? a.pos(0) : None();
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    bf_check_closed(b, "truncate of closed file");
    if (!b->writable) unsupported("truncate");   // bufferediobase_unsupported
    Locked lock(self);
    flush_and_rewind_unlocked(b);
    Ref res = call_method(raw_of(b), BELLA_NAME("truncate"), {pos});
    try {                                        // the cached position again
        raw_tell(b);
    } catch (const PyError&) {
    }
    return res;
}
Ref bf_write(Obj self, Args a) {                 // _io_BufferedWriter_write_impl
    onearg(a, bf_qualname(self, "write"));
    ReadBuffer buffer(a.pos(0));
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    Locked lock(self);
    if (bf_is_closed(b)) raise_new("ValueError", "write to closed file");   // after the lock (issue #31976)
    const std::int64_t len = static_cast<std::int64_t>(buffer.data.size());
    if (!valid_read(b) && !valid_write(b)) {
        b->pos = 0;
        b->raw_pos = 0;
    }
    std::int64_t avail = b->buffer_size - b->pos;
    if (len <= avail && len < b->buffer_size) {  // the fast path: all of it buffered
        std::memcpy(bf_data(b) + b->pos, buffer.data.data(), static_cast<std::size_t>(len));
        if (!valid_write(b) || b->write_pos > b->pos) b->write_pos = b->pos;
        adjust_position(b, b->pos + len);
        if (b->pos > b->write_end) b->write_end = b->pos;
        return int_from_i64(len);
    }
    std::optional<PyError> blocked;              // the current buffer written first
    try {
        flush_unlocked(b);
    } catch (const PyError& e) {
        if (!is_subclass(type_of(e.exc.get()), exception_class("BlockingIOError"))) rethrow(e);   // _buffered_check_blocking_error
        blocked.emplace(e);
    }
    if (blocked) {
        if (b->readable) reader_reset_buf(b);
        std::memmove(bf_data(b), bf_data(b) + b->write_pos, static_cast<std::size_t>(b->write_end - b->write_pos));   // room made
        b->write_end -= b->write_pos;
        b->raw_pos -= b->write_pos;
        b->pos -= b->write_pos;
        b->write_pos = 0;
        avail = b->buffer_size - b->write_end;
        if (len <= avail) {                      // all of it buffered: the error cleared
            std::memcpy(bf_data(b) + b->write_end, buffer.data.data(), static_cast<std::size_t>(len));
            b->write_end += len;
            b->pos += len;
            return int_from_i64(len);
        }
        std::memcpy(bf_data(b) + b->write_end, buffer.data.data(), static_cast<std::size_t>(avail));   // as much as fits
        b->write_end += avail;
        b->pos += avail;
        blocked.reset();                         // a new error, not the old one's characters_written changed
        set_blocking_error("write could not complete without blocking", avail);
    }
    std::int64_t offset = raw_offset(b);         // the raw stream at the logical position (issue #6629)
    if (offset != 0) {
        raw_seek(b, -offset, 1);
        b->raw_pos -= offset;
    }
    std::int64_t remaining = len, written = 0;   // then the octets themselves; the buffer is empty
    WriteSource source;
    bool have_source = false;
    while (remaining >= b->buffer_size) {
        if (!have_source) {
            source = write_source(a.pos(0), buffer.data);
            have_source = true;
        }
        std::int64_t n = raw_write(b, source.data.get(), source.first + written, len - written);
        if (n == -2) {                           // a non-blocking raw stream
            if (remaining > b->buffer_size) {    // as much as the buffer holds
                std::memcpy(bf_data(b), buffer.data.data() + written, static_cast<std::size_t>(b->buffer_size));
                b->raw_pos = 0;
                adjust_position(b, b->buffer_size);
                b->write_end = b->buffer_size;
                written += b->buffer_size;
                set_blocking_error("write could not complete without blocking", written);
            }
            break;                               // PyErr_Clear
        }
        written += n;
        remaining -= n;
        check_signals();
    }
    if (b->readable) reader_reset_buf(b);
    if (remaining > 0) {
        std::memcpy(bf_data(b), buffer.data.data() + written, static_cast<std::size_t>(remaining));
        written += remaining;
    }
    b->write_pos = 0;
    b->write_end = remaining;
    adjust_position(b, remaining);
    b->raw_pos = 0;
    return int_from_i64(written);
}
Ref bf_sizeof(Obj self, Args a) {
    noargs(a, bf_qualname(self, "__sizeof__"));
    return int_from_i64(static_cast<std::int64_t>(own_size(self)));
}
Ref bf_getstate(Obj self, Args a) {              // _PyIOBase_cannot_pickle
    noargs(a, bf_qualname(self, "__getstate__"));
    raise_new("TypeError", "cannot pickle '" + cut_utf8(short_type_name(self), 100) + "' instances");
}
Ref bf_repr(Obj self, Args a) {                  // buffered_repr, as the slot wrapper __repr__
    if (a.nkw != 0) raise_new("TypeError", "wrapper __repr__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    const std::string& type_name = type_of(self)->name;
    Ref nameobj;
    try {
        nameobj = optional_getattr(self, BELLA_NAME("name"));
    } catch (const PyError& e) {                 // a ValueError of a detached stream is no name
        if (!is_subclass(type_of(e.exc.get()), exception_class("ValueError"))) rethrow(e);
    }
    if (nameobj.get().is_unset()) return str_new("<" + type_name + ">");
    if (repr_enter(self) > 0) raise_new("RuntimeError", "reentrant call inside " + type_name + ".__repr__");
    ReprGuard guard{self};
    Ref shown = repr_of(nameobj.get());
    return str_new("<" + type_name + " name=" + name_arg(shown.get())->text + ">");
}
Ref bf_raw_get(Obj self) {                       // the member raw (_Py_T_OBJECT, Py_READONLY): None where it is NULL
    Obj raw = raw_of(bf(self));
    return raw.is_unset() ? none_ref() : Ref::share(raw);
}
void bf_raw_set(Obj, Obj) { raise_new("AttributeError", "readonly attribute"); }
Ref bf_finalizing_get(Obj self) { return Ref::steal(boolean(bf(self)->finalizing)); }
void bf_finalizing_set(Obj self, Obj value) {
    if (value.is_unset()) raise_new("TypeError", "can't delete numeric/char attribute");
    if (value != Obj::of(TRUE) && value != Obj::of(FALSE)) raise_new("TypeError", "attribute value type must be bool");
    bf(self)->finalizing = value == Obj::of(TRUE);
}

// the constructors: (raw, buffer_size=DEFAULT_BUFFER_SIZE) through the clinic's parser
std::pair<Obj, std::int64_t> bf_init_args(Args a, const char* fname, Ref& held) {
    Obj raw, size = absent();
    if (a.nkw == 0 && a.npos >= 1 && a.npos <= 2) {
        raw = a.pos(0);
        if (a.npos > 1) size = a.pos(1);
    } else {
        held = clinic_unpack(fname, {"raw", "buffer_size"}, 0, 1, 2, a);
        auto& items = static_cast<List*>(held.get().object())->items;
        raw = items[0];
        size = items[1];
    }
    return {raw, size == absent() ? DEFAULT_BUFFER_SIZE : ssize_index(size)};
}
bool exactly(Obj v, const ClassObject* c) { return type_of(v) == c; }   // Py_IS_TYPE
Ref bf_reader_init(Obj self, Args a) {
    Ref held;
    auto [raw, buffer_size] = bf_init_args(a, "BufferedReader", held);
    BufferedObject* b = bf(self);
    b->ok = 0;
    b->detached = false;
    check_ability(raw, BELLA_NAME("readable"), "File or stream is not readable.");
    set_raw(b, raw);
    b->buffer_size = buffer_size;
    b->readable = true;
    b->writable = false;
    buffered_init(b);
    reader_reset_buf(b);
    b->fast_closed_checks = exactly(self, types().buffered_reader_) && exactly(raw, types().file_io_);
    b->ok = 1;
    return none_ref();
}
Ref bf_writer_init(Obj self, Args a) {
    Ref held;
    auto [raw, buffer_size] = bf_init_args(a, "BufferedWriter", held);
    BufferedObject* b = bf(self);
    b->ok = 0;
    b->detached = false;
    check_ability(raw, BELLA_NAME("writable"), "File or stream is not writable.");
    set_raw(b, raw);
    b->readable = false;
    b->writable = true;
    b->buffer_size = buffer_size;
    buffered_init(b);
    writer_reset_buf(b);
    b->pos = 0;
    b->fast_closed_checks = exactly(self, types().buffered_writer_) && exactly(raw, types().file_io_);
    b->ok = 1;
    return none_ref();
}
Ref bf_random_init(Obj self, Args a) {
    Ref held;
    auto [raw, buffer_size] = bf_init_args(a, "BufferedRandom", held);
    BufferedObject* b = bf(self);
    b->ok = 0;
    b->detached = false;
    check_ability(raw, BELLA_NAME("seekable"), "File or stream is not seekable.");   // seekable, readable, writable (RL-750)
    check_ability(raw, BELLA_NAME("readable"), "File or stream is not readable.");
    check_ability(raw, BELLA_NAME("writable"), "File or stream is not writable.");
    set_raw(b, raw);
    b->buffer_size = buffer_size;
    b->readable = true;
    b->writable = true;
    buffered_init(b);
    reader_reset_buf(b);
    writer_reset_buf(b);
    b->pos = 0;
    b->fast_closed_checks = exactly(self, types().buffered_random_) && exactly(raw, types().file_io_);
    b->ok = 1;
    return none_ref();
}
Ref buffered_next_slot(Obj self, Args a) {       // the reader's and the random's tp_iternext, as the slot wrapper __next__
    if (a.nkw != 0) raise_new("TypeError", "wrapper __next__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    Ref v = buffered_iternext(self);
    if (!is_end(v)) return v;
    Ref exc = invoke(Obj::of(exception_class("StopIteration")), {});
    raise(exc.get());
}

// ---- BufferedRWPair (bufferedio.c): a reader and a writer together; its own fields are hidden ones too ----

Obj pair_field(Obj self, const char* which) { return static_cast<Extensible*>(self.object())->state(intern(which)); }
Ref forward_call(Obj target, const char* name, Args a) {   // _forward_call
    if (target.is_unset()) raise_new("ValueError", "I/O operation on uninitialized object");
    Ref func;
    try {
        func = getattr(target, intern(name));
    } catch (const PyError&) {
        func = Ref{};
    }
    if (func.get().is_unset()) {                 // PyErr_SetObject(PyExc_AttributeError, name)
        Ref text = str_new(name);
        Ref exc = invoke(Obj::of(exception_class("AttributeError")), {text.get()});
        raise(exc.get());
    }
    return invoke(func.get(), Args{a.data, a.npos, nullptr, 0});
}
void pair_varargs(Args a, const char* qualname) {   // METH_VARARGS: no keywords
    if (a.nkw != 0) raise_new("TypeError", std::string(qualname) + "() takes no keyword arguments");
}
Ref pair_read(Obj self, Args a) { pair_varargs(a, "BufferedRWPair.read"); return forward_call(pair_field(self, "reader"), "read", a); }
Ref pair_peek(Obj self, Args a) { pair_varargs(a, "BufferedRWPair.peek"); return forward_call(pair_field(self, "reader"), "peek", a); }
Ref pair_read1(Obj self, Args a) { pair_varargs(a, "BufferedRWPair.read1"); return forward_call(pair_field(self, "reader"), "read1", a); }
Ref pair_readinto(Obj self, Args a) {
    pair_varargs(a, "BufferedRWPair.readinto");
    return forward_call(pair_field(self, "reader"), "readinto", a);
}
Ref pair_readinto1(Obj self, Args a) {
    pair_varargs(a, "BufferedRWPair.readinto1");
    return forward_call(pair_field(self, "reader"), "readinto1", a);
}
Ref pair_write(Obj self, Args a) { pair_varargs(a, "BufferedRWPair.write"); return forward_call(pair_field(self, "writer"), "write", a); }
Ref pair_flush(Obj self, Args a) {
    noargs(a, "BufferedRWPair.flush");
    return forward_call(pair_field(self, "writer"), "flush", Args{});
}
Ref pair_readable(Obj self, Args a) {
    noargs(a, "BufferedRWPair.readable");
    return forward_call(pair_field(self, "reader"), "readable", Args{});
}
Ref pair_writable(Obj self, Args a) {
    noargs(a, "BufferedRWPair.writable");
    return forward_call(pair_field(self, "writer"), "writable", Args{});
}
Ref pair_close(Obj self, Args a) {
    noargs(a, "BufferedRWPair.close");
    std::optional<PyError> failed;
    try {
        Ref r = forward_call(pair_field(self, "writer"), "close", Args{});
    } catch (const PyError& e) {
        failed.emplace(e);
    }
    std::optional<PyError> second;
    Ref ret;
    try {
        ret = forward_call(pair_field(self, "reader"), "close", Args{});
    } catch (const PyError& e) {
        second.emplace(e);
    }
    if (failed) {                                // _PyErr_ChainExceptions1, then Py_CLEAR(ret)
        if (second) set_exception_field(second->exc.get(), "__context__", failed->exc.get());
        ret = Ref{};
    }
    if (second) reraise_as_is(second->exc.get());
    if (failed) reraise_as_is(failed->exc.get());
    return ret;
}
Ref pair_isatty(Obj self, Args a) {
    noargs(a, "BufferedRWPair.isatty");
    Ref ret = forward_call(pair_field(self, "writer"), "isatty", Args{});
    if (ret.get() != boolean(false)) return ret;   // True, or anything but False itself
    ret = Ref{};
    return forward_call(pair_field(self, "reader"), "isatty", Args{});
}
Ref pair_closed_get(Obj self) {
    Obj writer = pair_field(self, "writer");
    if (writer.is_unset()) raise_new("RuntimeError", "the BufferedRWPair object is being garbage-collected");
    return getattr(writer, BELLA_NAME("closed"));
}
Ref pair_init(Obj self, Args a) {
    ClassObject* pair = types().buffered_rwpair_;
    // the clinic refuses keywords for the exact type and for a class whose tp_new is the type's (RL-846)
    if (a.nkw != 0 && (type_of(self) == pair || type_lookup(type_of(self), BELLA_NAME("__new__")) == type_lookup(pair, BELLA_NAME("__new__"))))
        raise_new("TypeError", "BufferedRWPair() takes no keyword arguments");
    if (a.npos < 2) raise_new("TypeError", "BufferedRWPair expected at least 2 arguments, got " + std::to_string(a.npos));
    if (a.npos > 3) raise_new("TypeError", "BufferedRWPair expected at most 3 arguments, got " + std::to_string(a.npos));
    Obj reader = a.pos(0), writer = a.pos(1);
    std::int64_t buffer_size = a.npos > 2 ? ssize_index(a.pos(2)) : DEFAULT_BUFFER_SIZE;
    check_ability(reader, BELLA_NAME("readable"), "File or stream is not readable.");
    check_ability(writer, BELLA_NAME("writable"), "File or stream is not writable.");
    auto* p = static_cast<Extensible*>(self.object());
    Ref size = int_from_i64(buffer_size);
    // "self->reader = PyObject_CallFunction(...)": stored when the call returns, over what was there, which is never let go of
    // (RL-791); a failure stores NULL, and the writer's clears the reader
    Ref made_reader;
    try {
        made_reader = invoke(Obj::of(types().buffered_reader_), {reader, size.get()});
    } catch (const PyError& e) {
        p->state(intern("reader")) = Obj{};
        rethrow(e);
    }
    p->state(intern("reader")) = made_reader.release();
    Ref made_writer;
    try {
        made_writer = invoke(Obj::of(types().buffered_writer_), {writer, size.get()});
    } catch (const PyError& e) {
        p->state(intern("writer")) = Obj{};
        decref(std::exchange(p->state(intern("reader")), Obj{}));
        rethrow(e);
    }
    p->state(intern("writer")) = made_writer.release();
    return none_ref();
}


// ---- TextIOWrapper (textio.c) ----

TextIOObject* tio(Obj self) { return static_cast<TextIOObject*>(self.object()); }
Obj& fld(TextIOObject* t, TwField f) { return t->fields[f]; }
void tw_store(TextIOObject* t, TwField f, Ref v) { decref(std::exchange(t->fields[f], v.release())); }   // Py_XSETREF
void tw_clear(TextIOObject* t, TwField f) { decref(std::exchange(t->fields[f], Obj{})); }                // Py_CLEAR
// A field the C reads after a call back into the program, which may have emptied it (a reentrant __init__ that fails, detach,
// a reconfigure): where the C reads NULL through PyObject_CallMethodNoArgs or OneArg, or Py_IS_TYPE, CPython crashes, so the
// program stops by name; where through _PyObject_CallMethod or PyObject_CallMethodObjArgs, it is null_error's SystemError
// (RL-1186's class)
Obj live(TextIOObject* t, TwField f, const char* where) {
    Obj v = t->fields[f];
    if (v.is_unset()) {
        static const char* const names[TW_COUNT] = {"buffer", "encoding", "encoder", "decoder", "readnl", "decoded characters",
                                                    "pending bytes", "snapshot", "errors", "raw stream"};
        throw NotImplemented(std::string("TextIOWrapper.") + where + " after a call back into the program left it no " + names[f] +
                             " (CPython reads NULL there)");
    }
    return v;
}
Obj or_null_error(TextIOObject* t, TwField f) {
    Obj v = t->fields[f];
    if (v.is_unset()) raise_new("SystemError", "null argument to internal routine");
    return v;
}
std::int64_t str_length(Obj v) { return static_cast<std::int64_t>(static_cast<const Str*>(v.object())->length); }
Ref empty_str() { return Ref::share(Obj::of(intern(""))); }
bool rich_bool(Obj a, Obj b, CmpOp op) {         // PyObject_RichCompareBool: identity is equality
    if (a == b) {
        if (op == CmpOp::Eq) return true;
        if (op == CmpOp::Ne) return false;
    }
    Ref r = compare(op, a, b);
    return truth(r.get());
}
// PyUnicode_AsUTF8AndSize (str_utf8: a lone surrogate's UnicodeEncodeError); c_utf8 is PyUnicode_AsUTF8's C string, which ends
// at a NUL inside the text, and utf8_no_nul _PyUnicode_AsUTF8NoNUL's, which refuses one
std::string utf8_of(Obj s) {
    const Str* p = static_cast<const Str*>(s.object());
    if (p->ascii) return p->text;
    Ref encoded = str_utf8(s);
    return octets(encoded.get());
}
std::string c_utf8(Obj s) {
    std::string u = utf8_of(s);
    u.resize(std::min(u.size(), u.find('\0')));
    return u;
}
std::string utf8_no_nul(Obj s) {
    std::string u = utf8_of(s);
    if (u.find('\0') != std::string::npos) raise_new("ValueError", "embedded null character");
    return u;
}
// getargs' "i": PyLong_AsLong, then a C int's range
int format_i(Obj v) {
    std::int64_t x = c_long(v);
    if (x > INT32_MAX) raise_new("OverflowError", "signed integer is greater than maximum");
    if (x < INT32_MIN) raise_new("OverflowError", "signed integer is less than minimum");
    return static_cast<int>(x);
}
// PyUnicode_Join("", pieces): the one piece itself when it is an exact str, else the characters of all in a new one
Ref join_pieces(Obj list) {
    const auto& items = static_cast<List*>(list.object())->items;
    if (items.size() == 1 && is_exact_str(items[0])) return Ref::share(items[0]);
    if (items.empty()) return empty_str();
    std::u32string cps;
    for (Obj item : items) {
        const Str* s = static_cast<const Str*>(item.object());
        for (std::size_t i = 0; i < s->length; ++i) cps.push_back(s->at(i));
    }
    return str_from_codepoints(cps);
}
// PyUnicode_Append(&left, right): the shared empty string on either side gives the other, else a new string of both
Ref append_str(Ref left, Obj right) {
    Obj empty = Obj::of(intern(""));
    if (left.get() == empty) return Ref::share(right);
    if (right == empty) return left;
    const Str* a = static_cast<const Str*>(left.get().object());
    const Str* b = static_cast<const Str*>(right.object());
    std::u32string cps;
    cps.reserve(a->length + b->length);
    for (std::size_t i = 0; i < a->length; ++i) cps.push_back(a->at(i));
    for (std::size_t i = 0; i < b->length; ++i) cps.push_back(b->at(i));
    return str_from_codepoints(cps);
}

Ref concat_chars(Obj left, Obj right) {        // the characters of two strings in a new one
    const Str* a = static_cast<const Str*>(left.object());
    const Str* b = static_cast<const Str*>(right.object());
    std::u32string cps;
    cps.reserve(a->length + b->length);
    for (std::size_t i = 0; i < a->length; ++i) cps.push_back(a->at(i));
    for (std::size_t i = 0; i < b->length; ++i) cps.push_back(b->at(i));
    return str_from_codepoints(cps);
}
bool has_attr(Obj obj, const Str* name) {        // PyObject_HasAttrWithError
    Ref r = optional_getattr(obj, name);
    return !r.get().is_unset();
}
// PyBytes_Concat of the decoder's pending bytes and the chunk read (_PyBytes_Concat): either side when the other is empty and it
// is an exact bytes, else the octets of both in a new one; a side with no buffer "can't concat"
Ref concat_bytes(Obj a, Obj b) {
    std::optional<ReadBuffer> va, vb;
    bool ok = true;
    try {
        va.emplace(a);
        vb.emplace(b);
    } catch (const PyError&) {
        ok = false;
    }
    if (!ok) {
        va.reset();
        vb.reset();
        raise_new("TypeError", "can't concat " + cut_utf8(type_of(b)->name, 100) + " to " + cut_utf8(type_of(a)->name, 100));
    }
    if (va->data.empty() && type_of(b) == types().bytes) return Ref::share(b);
    if (vb->data.empty() && type_of(a) == types().bytes) return Ref::share(a);
    std::string data(va->data);
    data += vb->data;
    return bytes_new(data);
}

// buffer_access_safe: the buffer wherever there is one, whatever `ok` says, as the C hands it out during construction and
// finalisation (RL-806); its errors those of CHECK_ATTACHED
Ref tw_buffer(TextIOObject* t) {
    Obj b = fld(t, TW_BUFFER);
    if (b.is_unset()) {
        if (t->ok <= 0) raise_new("ValueError", "I/O operation on uninitialized object");
        raise_new("ValueError", "underlying buffer has been detached");
    }
    return Ref::share(b);
}
Ref buffer_getattr(TextIOObject* t, const Str* name) {
    Ref b = tw_buffer(t);
    return getattr(b.get(), name);
}
Ref buffer_call0(TextIOObject* t, const Str* name) {
    Ref b = tw_buffer(t);
    return call_method(b.get(), name);
}
Ref buffer_call1(TextIOObject* t, const Str* name, Obj arg) {
    Ref b = tw_buffer(t);
    return call_method(b.get(), name, {arg});
}
void tw_check_initialized(const TextIOObject* t) {   // CHECK_INITIALIZED
    if (t->ok <= 0) raise_new("ValueError", "I/O operation on uninitialized object");
}
void tw_check_attached(const TextIOObject* t) {  // CHECK_ATTACHED
    tw_check_initialized(t);
    if (t->detached) raise_new("ValueError", "underlying buffer has been detached");
}
Ref tw_closed_impl(TextIOObject* t) {            // _io_TextIOWrapper_closed_get_impl: one not (or no longer) initialised is closed
    if (t->ok <= 0) return Ref::steal(boolean(true));
    return buffer_getattr(t, BELLA_NAME("closed"));
}
// CHECK_CLOSED: the exact type asks the cached FileIO's descriptor (RL-832), or its own `closed`; a subclass iobase's check
void tw_check_closed(Obj self, TextIOObject* t) {
    if (type_of(self) == types().text_io_wrapper_) {
        bool closed;
        Obj raw = fld(t, TW_RAW);
        if (!raw.is_unset()) {
            closed = static_cast<FileIOObject*>(raw.object())->fd < 0;   // _PyFileIO_closed
        } else {
            Ref res = tw_closed_impl(t);
            closed = truth(res.get());
        }
        if (closed) raise_new("ValueError", "I/O operation on closed file.");
    } else {
        check_closed(self);                      // _PyIOBase_check_closed
    }
}
void file_flush(Obj obj) { Ref r = call_method(obj, BELLA_NAME("flush")); }   // _PyFile_Flush

// textio.c's encodefuncs: the codecs whose names the stream knows are encoded by its own functions, never by the encoder
constexpr const char* encodefunc_names[] = {"ascii", "iso8859-1", "utf-8", "utf-16-be", "utf-16-le", "utf-16", "utf-32-be", "utf-32-le", "utf-32"};
bool ascii_compatible(int f) { return f == ENCODE_ASCII || f == ENCODE_LATIN1 || f == ENCODE_UTF8; }   // is_asciicompat_encoding
Ref tw_encode(TextIOObject* t, Obj text) {       // (*self->encodefunc)(self, text)
    int f = t->encodefunc;
    if (!t->encoding_start_of_stream) {          // utf16_encode, utf32_encode: away from the start, no BOM and the machine's order
        if (f == ENCODE_UTF16) f = ENCODE_UTF16LE;
        else if (f == ENCODE_UTF32) f = ENCODE_UTF32LE;
    }
    return textio_encode(text, f, t->errors_c);
}

void tw_set_decoded(TextIOObject* t, Ref chars) {   // textiowrapper_set_decoded_chars
    tw_store(t, TW_DECODED, std::move(chars));
    t->decoded_chars_used = 0;
}
Ref tw_get_decoded(TextIOObject* t, std::int64_t n) {   // textiowrapper_get_decoded_chars
    Obj dc = fld(t, TW_DECODED);
    if (dc.is_unset()) return empty_str();
    std::int64_t avail = str_length(dc) - t->decoded_chars_used;
    if (n < 0 || n > avail) n = avail;
    Ref chars;
    if (t->decoded_chars_used > 0 || n < avail)  // the characters, whatever a subclass's __getitem__ gives (RL-721)
        chars = substring(dc, t->decoded_chars_used, t->decoded_chars_used + n);
    else
        chars = Ref::share(dc);                  // all of them: the decoder's result itself
    t->decoded_chars_used += n;
    return chars;
}
Ref tw_decode(Obj decoder, Obj data, bool eof) {   // _textiowrapper_decode: the exact newline decoder's C, else its method
    Ref chars;
    if (type_of(decoder) == types().nl_decoder_) chars = nl_decode_impl(decoder, data, eof);
    else chars = call_method(decoder, BELLA_NAME("decode"), {data, boolean(eof)});
    check_decoded(chars.get());
    return chars;
}

// _textiowrapper_writeflush: the pending octets in one bytes object to the buffer's write. A text kept pending (a short ASCII
// one, or what an encoder gave back as itself) is copied from its code units as the C copies PyUnicode_DATA, its length in
// characters: past Latin-1 the first of the wide string's bytes, as CPython's release build has them
void tw_writeflush(TextIOObject* t) {
    Obj pending = fld(t, TW_PENDING);
    if (pending.is_unset()) return;
    auto units_of = [](Obj s) {
        const Str* p = static_cast<const Str*>(s.object());
        return p->code_units().substr(0, p->length);
    };
    Ref b;
    if (is_bytes(pending)) {
        b = Ref::share(pending);
    } else if (is_str(pending)) {
        b = bytes_new(units_of(pending));
    } else {
        std::string data;
        data.reserve(static_cast<std::size_t>(t->pending_bytes_count));
        for (Obj item : static_cast<List*>(pending.object())->items) data += is_str(item) ? units_of(item) : std::string_view(octets(item));
        b = bytes_new(data);
    }
    t->pending_bytes_count = 0;
    decref(std::exchange(fld(t, TW_PENDING), Obj{}));
    Ref ret;
    std::optional<PyError> failed;
    while (true) {                               // "do { ret = write(b); } while (ret == NULL && _PyIO_trap_eintr());" (RL-656)
        try {
            ret = buffer_call1(t, BELLA_NAME("write"), b.get());
            break;
        } catch (const PyError& e) {
            if (trap_eintr(e)) continue;
            failed.emplace(e);
            break;
        }
    }
    b = Ref{};
    if (failed) reraise_as_is(failed->exc.get());
}

// textiowrapper_read_chunk: true unless at the end of the file. The decoded characters replace the old; when telling, the
// snapshot is the decoder's flag and the input that follows the point at which the decoder held nothing
bool tw_read_chunk(TextIOObject* t, std::int64_t size_hint) {
    if (fld(t, TW_DECODER).is_unset()) unsupported("not readable");
    Ref input_chunk, dec_flags, dec_buffer;      // released in the C's order on a failure: buffer, flags, chunk
    if (t->telling) {                            // the point at which the decoder's input buffer is empty, for tell()
        Ref state = call_method(fld(t, TW_DECODER), BELLA_NAME("getstate"));
        if (!is_kind(state.get(), Kind::Tuple)) raise_new("TypeError", "illegal decoder state");
        const auto& items = static_cast<Tuple*>(state.get().object())->items;
        if (items.size() != 2) raise_new("TypeError", "illegal decoder state");   // "OO;illegal decoder state"
        if (!is_bytes(items[0]))
            raise_new("TypeError", "illegal decoder state: the first item should be a bytes object, not '" + tp_name_200(items[0]) + "'");
        dec_buffer = Ref::share(items[0]);
        dec_flags = Ref::share(items[1]);
    }
    if (size_hint > 0) {
        double scaled = std::max(t->b2cratio, 1.0) * static_cast<double>(size_hint);
        // (Py_ssize_t) of a double past the range is what x86-64's conversion gives, INT64_MIN, so a read(sys.maxsize) reads by
        // chunks (RL-1136; the C's cast is undefined there)
        size_hint = scaled < 9223372036854775808.0 ? static_cast<std::int64_t>(scaled) : INT64_MIN;
    }
    {
        Ref chunk_size = int_from_i64(std::max(t->chunk_size, size_hint));
        input_chunk = buffer_call1(t, t->has_read1 ? BELLA_NAME("read1") : BELLA_NAME("read"), chunk_size.get());
    }
    std::optional<ReadBuffer> view;              // PyObject_GetBuffer: held while the decoder decodes the object itself (RL-716)
    bool viewed = true;
    try {
        view.emplace(input_chunk.get());
    } catch (const PyError&) {
        viewed = false;
    }
    if (!viewed)
        raise_new("TypeError", std::string("underlying ") + (t->has_read1 ? "read1" : "read") + "() should have returned a bytes-like object, not '" +
                                   tp_name_200(input_chunk.get()) + "'");
    auto nbytes = static_cast<std::int64_t>(view->data.size());
    bool eof = nbytes == 0;
    Ref decoded;
    try {
        decoded = tw_decode(live(t, TW_DECODER, "read"), input_chunk.get(), eof);
    } catch (const PyError& e) {
        view.reset();                            // PyBuffer_Release before the error goes on
        rethrow(e);
    }
    view.reset();
    std::int64_t nchars = str_length(decoded.get());
    tw_set_decoded(t, std::move(decoded));
    t->b2cratio = nchars > 0 ? static_cast<double>(nbytes) / static_cast<double>(nchars) : 0.0;
    if (nchars > 0) eof = false;
    if (t->telling) {                            // the next input at the snapshot point: dec_buffer + input_chunk (PyBytes_Concat)
        Ref next_input = concat_bytes(dec_buffer.get(), input_chunk.get());
        dec_buffer = Ref{};
        Ref snapshot = tuple_new({dec_flags.get(), next_input.get()});
        dec_flags = Ref{};
        tw_store(t, TW_SNAPSHOT, std::move(snapshot));
    }
    return !eof;
}

// _textiowrapper_readline
Ref tw_readline(Obj self, TextIOObject* t, std::int64_t limit) {
    tw_check_closed(self, t);
    tw_writeflush(t);
    std::int64_t start = 0, endpos = 0, chunked = 0, offset_to_buffer = 0;
    Ref line, chunks, remaining;
    while (true) {
        bool res = true;
        while (fld(t, TW_DECODED).is_unset() || str_length(fld(t, TW_DECODED)) == 0) {   // some data, if there is none
            try {
                res = tw_read_chunk(t, 0);
            } catch (const PyError& e) {
                if (trap_eintr(e)) continue;     // "if (_PyIO_trap_eintr()) continue;" (RL-656)
                rethrow(e);
            }
            if (!res) break;
        }
        if (!res) {                              // the end of the file
            tw_set_decoded(t, Ref{});
            tw_clear(t, TW_SNAPSHOT);
            start = endpos = offset_to_buffer = 0;
            break;
        }
        if (remaining.get().is_unset()) {
            line = Ref::share(fld(t, TW_DECODED));
            start = t->decoded_chars_used;
            offset_to_buffer = 0;
        } else {                                 // PyUnicode_Concat: neither is empty here, so a new string of both
            line = concat_chars(remaining.get(), fld(t, TW_DECODED));
            start = 0;
            offset_to_buffer = str_length(remaining.get());
            remaining = Ref{};
        }
        const Str* s = static_cast<const Str*>(line.get().object());
        std::int64_t line_len = static_cast<std::int64_t>(s->length);
        std::int64_t consumed = 0;
        std::u32string nl = fld(t, TW_READNL).is_unset() ? std::u32string{} : code_points(fld(t, TW_READNL));
        endpos = find_line_ending_in(t->readtranslate, t->readuniversal, nl, s, start, line_len, &consumed);
        if (endpos >= 0) {
            endpos += start;
            if (limit >= 0 && (endpos - start) + chunked >= limit) endpos = start + limit - chunked;
            break;
        }
        endpos = consumed + start;               // what can be put aside
        if (limit >= 0 && (endpos - start) + chunked >= limit) {   // no line ending, but the limit reached
            endpos = start + limit - chunked;
            break;
        }
        if (endpos > start) {                    // no line ending yet: the data put aside
            if (chunks.get().is_unset()) chunks = list_new({});
            Ref piece = substring(line.get(), start, endpos);
            list_append(chunks.get(), piece.get());
            chunked += str_length(piece.get());
        }
        if (endpos < line_len) remaining = substring(line.get(), endpos, line_len);   // to be put in front of the next chunk
        line = Ref{};
        tw_set_decoded(t, Ref{});                // the buffer consumed
    }
    if (!line.get().is_unset()) {                // the line ends in the current buffer
        t->decoded_chars_used = endpos - offset_to_buffer;
        if (start > 0 || endpos < str_length(line.get())) {
            Ref piece = substring(line.get(), start, endpos);
            line = std::move(piece);
        }
    }
    if (!remaining.get().is_unset()) {
        if (chunks.get().is_unset()) chunks = list_new({});
        list_append(chunks.get(), remaining.get());
        remaining = Ref{};
    }
    if (!chunks.get().is_unset()) {
        if (!line.get().is_unset()) list_append(chunks.get(), line.get());
        line = join_pieces(chunks.get());
        chunks = Ref{};
    }
    if (line.get().is_unset()) line = empty_str();
    return line;
}

// ---- cookies: the struct's 21 bytes read as one unsigned number, little-endian: start_pos (8 bytes), dec_flags,
// bytes_to_feed and chars_to_skip (4 each), need_eof (1); each field is its bits in its width (RL-736) ----
struct Cookie {
    std::int64_t start_pos = 0;
    std::int32_t dec_flags = 0, bytes_to_feed = 0, chars_to_skip = 0;
    std::int8_t need_eof = 0;
};
Cookie parse_cookie(Obj cookie_obj) {            // textiowrapper_parse_cookie: PyNumber_Long, then _PyLong_AsByteArray unsigned
    Ref number = int_from_number(cookie_obj);    // an int's subclass's __int__ is called (RL-669)
    bool negative = false;
    std::vector<std::uint64_t> words;
    int_words(number.get(), negative, words);
    number = Ref{};
    if (negative && !words.empty()) raise_new("OverflowError", "can't convert negative int to unsigned");
    words.resize(std::max<std::size_t>(words.size(), 3), 0);
    if (words.size() > 3 || (words[2] >> 40) != 0) raise_new("OverflowError", "int too big to convert");
    Cookie c;
    c.start_pos = static_cast<std::int64_t>(words[0]);
    c.dec_flags = static_cast<std::int32_t>(static_cast<std::uint32_t>(words[1]));
    c.bytes_to_feed = static_cast<std::int32_t>(static_cast<std::uint32_t>(words[1] >> 32));
    c.chars_to_skip = static_cast<std::int32_t>(static_cast<std::uint32_t>(words[2]));
    c.need_eof = static_cast<std::int8_t>(static_cast<std::uint8_t>(words[2] >> 32));
    return c;
}
Ref build_cookie(const Cookie& c) {              // textiowrapper_build_cookie
    std::vector<std::uint64_t> words{static_cast<std::uint64_t>(c.start_pos),
                                     static_cast<std::uint32_t>(c.dec_flags) | (std::uint64_t{static_cast<std::uint32_t>(c.bytes_to_feed)} << 32),
                                     static_cast<std::uint32_t>(c.chars_to_skip) | (std::uint64_t{static_cast<std::uint8_t>(c.need_eof)} << 32)};
    while (!words.empty() && words.back() == 0) words.pop_back();
    return int_from_words(false, std::move(words));
}
// _textiowrapper_decoder_setstate: at the start of the stream the decoder is reset, not given (b"", 0), for the codecs whose
// state there is not that (UTF-16's BOM)
void decoder_setstate(TextIOObject* t, const Cookie& c) {
    Ref res;
    if (c.start_pos == 0 && c.dec_flags == 0) {
        res = call_method(live(t, TW_DECODER, "tell"), BELLA_NAME("reset"));
    } else {
        Obj decoder = or_null_error(t, TW_DECODER);   // _PyObject_CallMethod
        Ref empty = bytes_new("");
        Ref flags = int_from_i64(c.dec_flags);
        Ref state = tuple_new({empty.get(), flags.get()});
        res = call_method(decoder, BELLA_NAME("setstate"), {state.get()});
    }
}
void encoder_reset(TextIOObject* t, bool start_of_stream) {   // _textiowrapper_encoder_reset
    Ref res;
    if (start_of_stream) {
        try {
            res = call_method(live(t, TW_ENCODER, "seek"), BELLA_NAME("reset"));
        } catch (const PyError& e) {
            t->encoding_start_of_stream = true;
            rethrow(e);
        }
        t->encoding_start_of_stream = true;
    } else {
        try {
            res = call_method(live(t, TW_ENCODER, "seek"), BELLA_NAME("setstate"), {Obj::small(0)});
        } catch (const PyError& e) {
            t->encoding_start_of_stream = false;
            rethrow(e);
        }
        t->encoding_start_of_stream = false;
    }
}

// ---- construction ----

void validate_newline(const std::optional<std::string>& newline) {
    if (newline && !newline->empty() && *newline != "\n" && *newline != "\r" && *newline != "\r\n")
        raise_new("ValueError", "illegal newline value: " + *newline);
}
void set_newline(TextIOObject* t, const std::optional<std::string>& newline) {   // set_newline: the new readnl, then the old let go
    Obj old = std::exchange(fld(t, TW_READNL), newline ? str_new(*newline).release() : Obj{});
    t->readuniversal = !newline || newline->empty();
    t->readtranslate = !newline;
    t->writetranslate = !newline || !newline->empty();
    t->writenl.clear();                          // NULL: \n
    if (!t->readuniversal && newline && *newline != "\n") t->writenl = *newline;
    decref(old);
}
Ref incremental_codec(Obj codec_info, const Str* attr, const std::string& errors) {   // codec_makeincrementalcodec
    Ref factory = getattr(codec_info, attr);
    Ref e = str_new(errors);
    return invoke(factory.get(), {e.get()});
}
void set_decoder(TextIOObject* t, Obj codec_info, const std::string& errors) {   // _textiowrapper_set_decoder
    Ref res = buffer_call0(t, BELLA_NAME("readable"));
    bool r = truth(res.get());
    res = Ref{};
    if (!r) return;
    tw_clear(t, TW_DECODER);
    fld(t, TW_DECODER) = incremental_codec(codec_info, BELLA_NAME("incrementaldecoder"), errors).release();
    if (t->readuniversal) {
        Ref nl = invoke(Obj::of(types().nl_decoder_), {fld(t, TW_DECODER), boolean(t->readtranslate)});
        tw_store(t, TW_DECODER, std::move(nl));
    }
}
void set_encoder(TextIOObject* t, Obj codec_info, const std::string& errors) {   // _textiowrapper_set_encoder
    Ref res = buffer_call0(t, BELLA_NAME("writable"));
    bool r = truth(res.get());
    res = Ref{};
    if (!r) return;
    tw_clear(t, TW_ENCODER);
    t->encodefunc = ENCODE_NONE;
    fld(t, TW_ENCODER) = incremental_codec(codec_info, BELLA_NAME("incrementalencoder"), errors).release();
    Ref name = optional_getattr(codec_info, BELLA_NAME("name"));   // the codec's normalised name
    if (!name.get().is_unset() && is_str(name.get())) {
        const std::string& text = static_cast<const Str*>(name.get().object())->text;
        for (int i = 0; i < static_cast<int>(std::size(encodefunc_names)); ++i)
            if (text == encodefunc_names[i]) {
                t->encodefunc = i;
                break;
            }
    }
}
void fix_encoder_state(TextIOObject* t) {        // _textiowrapper_fix_encoder_state
    if (!t->seekable || fld(t, TW_ENCODER).is_unset()) return;
    t->encoding_start_of_stream = true;
    Ref cookie = buffer_call0(t, BELLA_NAME("tell"));
    bool zero = rich_bool(cookie.get(), Obj::small(0), CmpOp::Eq);
    cookie = Ref{};
    if (!zero) {
        t->encoding_start_of_stream = false;
        Ref res = call_method(live(t, TW_ENCODER, "__init__"), BELLA_NAME("setstate"), {Obj::small(0)});
    }
}
Ref lookup_text_encoding(const std::string& encoding) {   // _PyCodec_LookupTextEncoding(encoding, NULL)
    ensure_codecs();
    Ref name = str_new(encoding);
    return invoke(codec_hooks().lookup_text.get(), {name.get(), None()});
}
// "TextIOWrapper() argument 'encoding' must be str or None, not int": _PyArg_BadArgument's %.50s of the type's name
[[noreturn]] void bad_argument(const std::string& fname, const std::string& display, const char* expected, Obj arg) {
    raise_new("TypeError", fname + "() " + display + " must be " + expected + ", not " + (arg == None() ? std::string("None") : cut_utf8(type_of(arg)->name, 50)));
}
std::optional<std::string> optional_c_string(Obj v, const char* which) {   // str(accept={str, NoneType}): None, or a C string
    if (v == None() || v == absent()) return std::nullopt;
    if (!is_str(v)) bad_argument("TextIOWrapper", std::string("argument '") + which + "'", "str or None", v);
    return utf8_no_nul(v);
}

// _io_TextIOWrapper___init___impl, after the clinic's conversions (encoding, newline, the two truths)
void tw_init(TextIOObject* t, Obj buffer, std::optional<std::string> encoding, Obj errors, const std::optional<std::string>& newline,
             bool line_buffering, bool write_through) {
    t->ok = 0;
    t->detached = false;
    if (errors == None() || errors == absent()) {
        errors = Obj::of(BELLA_NAME("strict"));
    } else if (!is_str(errors)) {                // checked here, after the object is said not initialised (RL-824)
        raise_new("TypeError", "TextIOWrapper() argument 'errors' must be str or None, not " + cut_utf8(type_of(errors)->name, 50));
    }
    std::string errors_str = utf8_no_nul(errors);
    validate_newline(newline);
    // what an earlier __init__ left, cleared in this order (RL-819)
    for (TwField f : {TW_BUFFER, TW_ENCODING, TW_ENCODER, TW_DECODER, TW_READNL, TW_DECODED, TW_PENDING, TW_SNAPSHOT, TW_ERRORS, TW_RAW})
        tw_clear(t, f);
    t->decoded_chars_used = 0;
    t->pending_bytes_count = 0;
    t->encodefunc = ENCODE_NONE;
    t->b2cratio = 0.0;
    if (!encoding) encoding = "utf-8";           // the UTF-8 mode's default (D-15)
    else if (*encoding == "locale") encoding = "UTF-8";   // _Py_GetLocaleEncodingObject (D-15)
    fld(t, TW_ENCODING) = str_new(*encoding).release();
    Ref codec_info;
    try {
        codec_info = lookup_text_encoding(*encoding);
    } catch (const PyError& e) {
        tw_clear(t, TW_ENCODING);
        rethrow(e);
    }
    incref(errors);
    fld(t, TW_ERRORS) = errors;
    t->errors_c = errors_str;
    t->chunk_size = 8192;
    t->line_buffering = line_buffering;
    t->write_through = write_through;
    set_newline(t, newline);
    incref(buffer);
    fld(t, TW_BUFFER) = buffer;
    set_decoder(t, codec_info.get(), errors_str);
    set_encoder(t, codec_info.get(), errors_str);
    codec_info = Ref{};
    // "Cache the raw FileIO object to speed up 'closed' checks": an exact buffered stream over an exact FileIO, held from here
    // on, past detach(), and asked, not the buffer, whether the file is closed (RL-832)
    const ClassObject* kind = type_of(buffer);
    if (kind == types().buffered_reader_ || kind == types().buffered_writer_ || kind == types().buffered_random_) {
        Ref raw = optional_getattr(buffer, BELLA_NAME("raw"));
        if (!raw.get().is_unset() && type_of(raw.get()) == types().file_io_) fld(t, TW_RAW) = raw.release();
    }
    Ref res = call_method(buffer, BELLA_NAME("seekable"));
    bool r = truth(res.get());
    res = Ref{};
    t->seekable = t->telling = r;
    t->has_read1 = has_attr(buffer, BELLA_NAME("read1"));   // PyObject_HasAttrWithError
    t->encoding_start_of_stream = false;
    fix_encoder_state(t);
    t->ok = 1;
}
Ref tw_init_slot(Obj self, Args a) {             // the clinic: buffer, encoding=None, errors=None, newline=None, line_buffering, write_through
    Obj given[6] = {absent(), absent(), absent(), absent(), absent(), absent()};
    Ref held;
    if (a.nkw == 0 && a.npos >= 1 && a.npos <= 6) {
        for (std::size_t i = 0; i < a.npos; ++i) given[i] = a.pos(i);
    } else {
        held = clinic_unpack("TextIOWrapper", {"buffer", "encoding", "errors", "newline", "line_buffering", "write_through"}, 0, 1, 6, a);
        auto& items = static_cast<List*>(held.get().object())->items;
        for (std::size_t i = 0; i < 6; ++i) given[i] = items[i];
    }
    std::optional<std::string> encoding = optional_c_string(given[1], "encoding");
    std::optional<std::string> newline = optional_c_string(given[3], "newline");
    bool line_buffering = given[4] != absent() && truth(given[4]);
    bool write_through = given[5] != absent() && truth(given[5]);
    tw_init(tio(self), given[0], std::move(encoding), given[2], newline, line_buffering, write_through);
    return none_ref();
}

// ---- the methods ----

Ref tw_detach(Obj self, Args a) {
    noargs(a, "TextIOWrapper.detach");
    TextIOObject* t = tio(self);
    file_flush(self);
    Ref buffer = tw_buffer(t);                   // "_PyFile_Flush could detach before returning"
    tw_clear(t, TW_BUFFER);
    t->detached = true;
    return buffer;
}
Ref tw_write(Obj self, Args a) {
    onearg(a, "TextIOWrapper.write");
    Obj given = a.pos(0);
    if (!is_str(given)) bad_argument("write", "argument", "str", given);
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    tw_check_closed(self, t);
    if (fld(t, TW_ENCODER).is_unset()) unsupported("not writable");
    Ref text = Ref::share(given);
    std::int64_t textlen = str_length(given);
    auto has = [](Obj s, char c) { return static_cast<const Str*>(s.object())->text.find(c) != std::string::npos; };   // UTF-8: no byte of a newline inside another character
    bool haslf = false;
    if ((t->writetranslate && !t->writenl.empty()) || t->line_buffering)
        if (has(text.get(), '\n')) haslf = true;
    if (haslf && t->writetranslate && !t->writenl.empty()) {   // the text's own replace
        Ref lf = str_new("\n");
        Ref nl = str_new(t->writenl);
        text = call_method(text.get(), BELLA_NAME("replace"), {lf.get(), nl.get()});
    }
    bool text_needflush = t->write_through;
    bool needflush = t->line_buffering && (haslf || has(text.get(), '\r'));
    Ref b;
    if (t->encodefunc != ENCODE_NONE) {
        if (!is_str(text.get())) throw NotImplemented("TextIOWrapper.write: a str whose replace() returns no str (the C reads it as one)");
        const Str* s = static_cast<const Str*>(text.get().object());
        // kept as it is until the flush (bpo-43260); its length is the translated text's (RL-1181)
        if (s->ascii && static_cast<std::int64_t>(s->length) <= t->chunk_size && ascii_compatible(t->encodefunc)) {
            b = Ref::share(text.get());
        } else {
            try {
                b = tw_encode(t, text.get());
            } catch (const PyError& e) {
                t->encoding_start_of_stream = false;   // set before the C looks at the result
                rethrow(e);
            }
        }
        t->encoding_start_of_stream = false;
    } else {
        b = call_method(live(t, TW_ENCODER, "write"), BELLA_NAME("encode"), {text.get()});
    }
    bool same = b.get() == text.get();
    text = Ref{};
    if (!same && !is_bytes(b.get())) {
        std::string message = "encoder should return a bytes object, not '" + tp_name_200(b.get()) + "'";
        b = Ref{};
        raise_new("TypeError", message);
    }
    if (same && !is_str(b.get())) throw NotImplemented("TextIOWrapper.write: an encoder that returns its argument, which is no str (the C reads it as one)");
    std::int64_t bytes_len = same ? str_length(b.get()) : static_cast<std::int64_t>(octets(b.get()).size());
    if (bytes_len >= t->chunk_size) {            // no concatenating of large data: the pending octets go first (gh-87426)
        while (!fld(t, TW_PENDING).is_unset()) tw_writeflush(t);
    }
    if (bytes_len > 0) {
        Obj& pending = fld(t, TW_PENDING);
        if (pending.is_unset()) {
            pending = b.release();
        } else if (!is_kind(pending, Kind::List)) {
            Ref list = list_new({pending, b.get()});
            decref(std::exchange(pending, list.release()));
            b = Ref{};
        } else {
            list_append(pending, b.get());
            b = Ref{};
        }
        t->pending_bytes_count += bytes_len;
    } else {
        b = Ref{};
    }
    if (t->pending_bytes_count >= t->chunk_size || needflush || text_needflush) tw_writeflush(t);
    if (needflush) {
        Ref buffer = tw_buffer(t);
        file_flush(buffer.get());
    }
    if (!fld(t, TW_SNAPSHOT).is_unset()) {
        tw_set_decoded(t, Ref{});
        tw_clear(t, TW_SNAPSHOT);
    }
    if (!fld(t, TW_DECODER).is_unset()) Ref r = call_method(fld(t, TW_DECODER), BELLA_NAME("reset"));
    return int_from_i64(textlen);
}
Ref tw_read(Obj self, Args a) {
    clinic(a, "read", "TextIOWrapper.read", 0, 1);
    std::int64_t n = a.npos > 0 ? optional_ssize(a.pos(0), -1) : -1;
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    tw_check_closed(self, t);
    if (fld(t, TW_DECODER).is_unset()) unsupported("not readable");
    tw_writeflush(t);
    if (n < 0) {                                 // all of it
        Ref bytes = buffer_call0(t, BELLA_NAME("read"));
        if (bytes.get() == None()) {
            bytes = Ref{};
            raise_new("BlockingIOError", "Read returned None.");
        }
        Obj decoder = live(t, TW_DECODER, "read");   // whatever read() gave: the decoder says what it takes (RL-717)
        Ref decoded = type_of(decoder) == types().nl_decoder_ ? nl_decode_impl(decoder, bytes.get(), true)
                                                               : call_method(decoder, BELLA_NAME("decode"), {bytes.get(), boolean(true)});
        bytes = Ref{};
        check_decoded(decoded.get());
        Ref result = tw_get_decoded(t, -1);
        result = append_str(std::move(result), decoded.get());   // PyUnicode_AppendAndDel (RL-718)
        decoded = Ref{};
        if (!fld(t, TW_SNAPSHOT).is_unset()) {
            tw_set_decoded(t, Ref{});
            tw_clear(t, TW_SNAPSHOT);
        }
        return result;
    }
    std::int64_t remaining = n;
    Ref result = tw_get_decoded(t, n);
    remaining -= str_length(result.get());
    Ref chunks;
    while (remaining > 0) {                      // chunks until there are n characters
        bool res;
        try {
            res = tw_read_chunk(t, remaining);
        } catch (const PyError& e) {
            if (trap_eintr(e)) continue;
            rethrow(e);
        }
        if (!res) break;                         // the end of the file
        if (chunks.get().is_unset()) chunks = list_new({});
        if (str_length(result.get()) > 0) list_append(chunks.get(), result.get());
        result = Ref{};
        result = tw_get_decoded(t, remaining);
        remaining -= str_length(result.get());
    }
    if (!chunks.get().is_unset()) {              // a join of the pieces, even where one is all of it (RL-718)
        list_append(chunks.get(), result.get());
        result = join_pieces(chunks.get());
        chunks = Ref{};
    }
    return result;
}
Ref tw_readline_m(Obj self, Args a) {
    clinic(a, "readline", "TextIOWrapper.readline", 0, 1);
    std::int64_t size = a.npos > 0 ? ssize_index(a.pos(0)) : -1;
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    return tw_readline(self, t, size);
}
Ref tw_flush(Obj self, Args a) {
    noargs(a, "TextIOWrapper.flush");
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    tw_check_closed(self, t);
    t->telling = t->seekable;
    tw_writeflush(t);
    return buffer_call0(t, BELLA_NAME("flush"));
}
Ref tw_close(Obj self, Args a) {
    noargs(a, "TextIOWrapper.close");
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    Ref res = tw_closed_impl(t);
    bool closed = truth(res.get());
    res = Ref{};
    if (closed) return none_ref();               // already closed
    if (t->detached) return none_ref();          // gh-142594
    if (t->finalizing) {
        try {
            Ref r = buffer_call1(t, BELLA_NAME("_dealloc_warn"), self);
        } catch (const PyError&) {               // PyErr_Clear
        }
    }
    std::optional<PyError> failed, second;
    try {
        file_flush(self);
    } catch (const PyError& e) {
        failed.emplace(e);
    }
    Ref ret;
    try {
        ret = buffer_call0(t, BELLA_NAME("close"));
    } catch (const PyError& e) {
        second.emplace(e);
    }
    if (failed) {                                // _PyErr_ChainExceptions1, then Py_CLEAR(res) (RL-472, RL-759)
        if (second) set_exception_field(second->exc.get(), "__context__", failed->exc.get());
        ret = Ref{};
    }
    if (second) reraise_as_is(second->exc.get());
    if (failed) reraise_as_is(failed->exc.get());
    return ret;
}
Ref tw_fileno(Obj self, Args a) {
    noargs(a, "TextIOWrapper.fileno");
    return buffer_call0(tio(self), BELLA_NAME("fileno"));
}
Ref tw_seekable(Obj self, Args a) {
    noargs(a, "TextIOWrapper.seekable");
    return buffer_call0(tio(self), BELLA_NAME("seekable"));
}
Ref tw_readable(Obj self, Args a) {
    noargs(a, "TextIOWrapper.readable");
    return buffer_call0(tio(self), BELLA_NAME("readable"));
}
Ref tw_writable(Obj self, Args a) {
    noargs(a, "TextIOWrapper.writable");
    return buffer_call0(tio(self), BELLA_NAME("writable"));
}
Ref tw_isatty(Obj self, Args a) {
    noargs(a, "TextIOWrapper.isatty");
    return buffer_call0(tio(self), BELLA_NAME("isatty"));
}
Ref tw_truncate(Obj self, Args a) {
    clinic(a, "truncate", "TextIOWrapper.truncate", 0, 1);
    Obj pos = a.npos > 0 ? a.pos(0) : None();
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    file_flush(self);
    return buffer_call1(t, BELLA_NAME("truncate"), pos);
}
Ref tw_seek(Obj self, Args a) {
    clinic(a, "seek", "TextIOWrapper.seek", 1, 2);
    Ref cookie_obj = Ref::share(a.pos(0));
    int whence = a.npos > 1 ? c_int(a.pos(1)) : 0;
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    tw_check_closed(self, t);
    if (!t->seekable) unsupported("underlying stream is not seekable");
    Obj zero = Obj::small(0);
    switch (whence) {
        case 1:                                  // SEEK_CUR: to the current position, which syncs the buffer
            if (!rich_bool(cookie_obj.get(), zero, CmpOp::Eq)) unsupported("can't do nonzero cur-relative seeks");
            cookie_obj = Ref{};
            cookie_obj = call_method(self, BELLA_NAME("tell"));
            break;
        case 2: {                                // SEEK_END
            if (!rich_bool(cookie_obj.get(), zero, CmpOp::Eq)) unsupported("can't do nonzero end-relative seeks");
            file_flush(self);
            tw_set_decoded(t, Ref{});
            tw_clear(t, TW_SNAPSHOT);
            if (!fld(t, TW_DECODER).is_unset()) Ref r = call_method(fld(t, TW_DECODER), BELLA_NAME("reset"));
            Ref buf = tw_buffer(t);
            Ref two = int_from_i64(2);
            Ref res = call_method(buf.get(), BELLA_NAME("seek"), {zero, two.get()});
            buf = Ref{};
            cookie_obj = Ref{};
            if (!fld(t, TW_ENCODER).is_unset()) encoder_reset(t, rich_bool(res.get(), zero, CmpOp::Eq));   // at 0: the start
            return res;
        }
        case 0:
            break;
        default:
            raise_new("ValueError", "invalid whence (" + std::to_string(whence) + ", should be 0, 1 or 2)");
    }
    if (rich_bool(cookie_obj.get(), zero, CmpOp::Lt)) {
        Ref shown = repr_of(cookie_obj.get());
        raise_new("ValueError", "negative seek position " + name_arg(shown.get())->text);
    }
    file_flush(self);
    // back to the safe start point, and read(chars_to_skip) replayed from there
    Cookie cookie = parse_cookie(cookie_obj.get());
    {
        Ref posobj = int_from_i64(cookie.start_pos);
        Ref res = buffer_call1(t, BELLA_NAME("seek"), posobj.get());
    }
    tw_set_decoded(t, Ref{});
    tw_clear(t, TW_SNAPSHOT);
    if (!fld(t, TW_DECODER).is_unset()) decoder_setstate(t, cookie);
    if (cookie.chars_to_skip) {                  // as _read_chunk: the decoder fed, a snapshot kept
        Ref to_feed = int_from_i64(cookie.bytes_to_feed);
        Ref input_chunk = buffer_call1(t, BELLA_NAME("read"), to_feed.get());
        to_feed = Ref{};
        if (!is_bytes(input_chunk.get())) {
            std::string message = "underlying read() should have returned a bytes object, not '" + tp_name_200(input_chunk.get()) + "'";
            input_chunk = Ref{};
            raise_new("TypeError", message);
        }
        Ref flags = int_from_i64(cookie.dec_flags);
        tw_store(t, TW_SNAPSHOT, tuple_new({flags.get(), input_chunk.get()}));
        if (fld(t, TW_DECODER).is_unset()) raise_new("SystemError", "null argument to internal routine");   // PyObject_CallMethodObjArgs(NULL, ...)
        Ref decoded = call_method(fld(t, TW_DECODER), BELLA_NAME("decode"), {input_chunk.get(), boolean(cookie.need_eof != 0)});
        check_decoded(decoded.get());
        tw_set_decoded(t, std::move(decoded));
        if (str_length(fld(t, TW_DECODED)) < cookie.chars_to_skip) raise_new("OSError", "can't restore logical file position");
        t->decoded_chars_used = cookie.chars_to_skip;
    } else {
        Ref flags = int_from_i64(cookie.dec_flags);
        Ref empty = bytes_new("");
        tw_store(t, TW_SNAPSHOT, tuple_new({flags.get(), empty.get()}));
    }
    if (!fld(t, TW_ENCODER).is_unset()) encoder_reset(t, cookie.start_pos == 0 && cookie.dec_flags == 0);   // the BOM
    return cookie_obj;
}
// tell's DECODER_GETSTATE: the decoder's pending bytes' length and its flag ("Oi;illegal decoder state": the flag converted
// before the first item is looked at, RL-737)
std::pair<std::int64_t, int> tell_state(TextIOObject* t) {
    Ref state = call_method(live(t, TW_DECODER, "tell"), BELLA_NAME("getstate"));
    if (!is_kind(state.get(), Kind::Tuple)) raise_new("TypeError", "illegal decoder state");
    const auto& items = static_cast<Tuple*>(state.get().object())->items;
    if (items.size() != 2) raise_new("TypeError", "illegal decoder state");
    int flags = format_i(items[1]);
    if (!is_bytes(items[0]))
        raise_new("TypeError", "illegal decoder state: the first item should be a bytes object, not '" + tp_name_200(items[0]) + "'");
    return {static_cast<std::int64_t>(octets(items[0]).size()), flags};
}
std::int64_t tell_decode(TextIOObject* t, std::string_view data) {   // DECODER_DECODE: decode(bytes), the characters' count
    Obj decoder = or_null_error(t, TW_DECODER);   // _PyObject_CallMethod
    Ref bytes = bytes_new(data);
    Ref decoded = call_method(decoder, BELLA_NAME("decode"), {bytes.get()});
    check_decoded(decoded.get());
    return str_length(decoded.get());
}
Ref tw_tell(Obj self, Args a) {
    noargs(a, "TextIOWrapper.tell");
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    tw_check_closed(self, t);
    if (!t->seekable) unsupported("underlying stream is not seekable");
    if (!t->telling) raise_new("OSError", "telling position disabled by next() call");
    tw_writeflush(t);
    file_flush(self);
    Ref posobj = buffer_call0(t, BELLA_NAME("tell"));
    if (fld(t, TW_DECODER).is_unset() || fld(t, TW_SNAPSHOT).is_unset()) return posobj;
    Cookie cookie;
    {
        Ref i = is_int(posobj.get()) ? Ref::share(posobj.get()) : int_index_of(posobj.get());   // PyLong_AsLongLong
        posobj = Ref{};
        if (!int_fits_i64(i.get(), cookie.start_pos)) raise_new("OverflowError", "Python int too large to convert to C long");   // RL-1183
    }
    // the snapshot's flag as a C int ("iO"), and its bytes, held: a reentrant seek can drop the snapshot
    Ref snapshot = Ref::share(live(t, TW_SNAPSHOT, "tell"));
    const auto& snap = static_cast<Tuple*>(snapshot.get().object())->items;
    cookie.dec_flags = format_i(snap[0]);
    Ref next_input = Ref::share(snap[1]);
    snapshot = Ref{};
    const std::string& input = octets(next_input.get());
    cookie.start_pos -= static_cast<std::int64_t>(input.size());
    if (t->decoded_chars_used == 0) return build_cookie(cookie);   // not moved from the snapshot point
    std::int64_t chars_to_skip = t->decoded_chars_used;
    Ref saved_state = call_method(live(t, TW_DECODER, "tell"), BELLA_NAME("getstate"));   // given back at the end
    std::optional<PyError> failed;
    try {
        // a fast search for a start point close to the position
        auto skip_bytes = static_cast<std::int64_t>(t->b2cratio * static_cast<double>(chars_to_skip));
        std::int64_t skip_back = 1;
        // the C asserts skip_bytes <= len(next_input) and, built without the assert, reads past the snapshot's bytes when the
        // ratio is stale after a seek; the cap keeps the asserted invariant
        skip_bytes = std::min(skip_bytes, static_cast<std::int64_t>(input.size()));
        while (skip_bytes > 0) {
            decoder_setstate(t, cookie);
            std::int64_t chars_decoded = tell_decode(t, std::string_view(input).substr(0, static_cast<std::size_t>(skip_bytes)));
            if (chars_decoded <= chars_to_skip) {
                auto [pending, flags] = tell_state(t);
                if (pending == 0) {              // before the position, and no bytes held in the decoder
                    cookie.dec_flags = flags;
                    chars_to_skip -= chars_decoded;
                    break;
                }
                skip_bytes -= pending;
                skip_back = 1;
            } else {
                skip_bytes -= skip_back;
                skip_back *= 2;
            }
        }
        if (skip_bytes <= 0) {
            skip_bytes = 0;
            decoder_setstate(t, cookie);
        }
        cookie.start_pos += skip_bytes;
        cookie.chars_to_skip = static_cast<std::int32_t>(chars_to_skip);
        if (chars_to_skip != 0) {                // a byte at a time from there, noting the last safe start point on the way
            std::int64_t chars_decoded = 0;
            auto at = static_cast<std::size_t>(skip_bytes);
            const std::size_t end = input.size();
            while (at < end) {
                chars_decoded += tell_decode(t, std::string_view(input).substr(at, 1));
                cookie.bytes_to_feed += 1;
                auto [pending, flags] = tell_state(t);
                if (pending == 0 && chars_decoded <= chars_to_skip) {   // a safe start point
                    cookie.start_pos += cookie.bytes_to_feed;
                    chars_to_skip -= chars_decoded;
                    cookie.dec_flags = flags;
                    cookie.bytes_to_feed = 0;
                    chars_decoded = 0;
                }
                if (chars_decoded >= chars_to_skip) break;
                ++at;
            }
            if (at == end) {                     // not enough decoded data: the end signalled to get more
                Obj decoder = or_null_error(t, TW_DECODER);   // _PyObject_CallMethod
                Ref empty = bytes_new("");
                Ref decoded = call_method(decoder, BELLA_NAME("decode"), {empty.get(), boolean(true)});
                check_decoded(decoded.get());
                chars_decoded += str_length(decoded.get());
                cookie.need_eof = 1;
                if (chars_decoded < chars_to_skip) raise_new("OSError", "can't reconstruct logical file position");
            }
        }
    } catch (const PyError& e) {
        failed.emplace(e);
    }
    next_input = Ref{};
    if (failed) {
        // "fail:": the decoder given its state back with the error pending, and what that raises has the error as its context
        // (_PyErr_ChainExceptions1, RL-742)
        std::optional<PyError> second;
        try {
            Ref r = call_method(live(t, TW_DECODER, "tell"), BELLA_NAME("setstate"), {saved_state.get()});
        } catch (const PyError& e) {
            second.emplace(e);
        }
        saved_state = Ref{};
        if (second) {
            set_exception_field(second->exc.get(), "__context__", failed->exc.get());
            reraise_as_is(second->exc.get());
        }
        reraise_as_is(failed->exc.get());
    }
    Ref r = call_method(live(t, TW_DECODER, "tell"), BELLA_NAME("setstate"), {saved_state.get()});
    saved_state = Ref{};
    r = Ref{};
    cookie.chars_to_skip = static_cast<std::int32_t>(chars_to_skip);   // the last safe start point's
    return build_cookie(cookie);
}

// reconfigure (the author's decision of 2026-12-03 on RL-1147): the arguments' types, the refusal once something is read,
// the newline, the two flags, a flush, then the newline and the encoding set
std::int64_t optional_bool(Obj v, bool default_value) {   // convert_optional_bool: None keeps it, else PyLong_AsLong != 0
    if (v == None()) return default_value;
    return c_long(v) != 0;
}
void change_encoding(TextIOObject* t, Obj encoding, Obj errors, bool newline_changed) {   // textiowrapper_change_encoding
    if (encoding == None() && errors == None() && !newline_changed) return;
    Ref enc, err;
    if (encoding == None()) {
        if (fld(t, TW_ENCODING).is_unset()) throw NotImplemented("TextIOWrapper.reconfigure() of a stream with no encoding (the C reads NULL)");
        enc = Ref::share(fld(t, TW_ENCODING));
        err = Ref::share(errors == None() ? live(t, TW_ERRORS, "reconfigure") : errors);
    } else {
        enc = static_cast<const Str*>(encoding.object())->text == "locale" ? str_new("UTF-8") : Ref::share(encoding);   // (D-15)
        err = Ref::share(errors == None() ? Obj::of(BELLA_NAME("strict")) : errors);
    }
    std::string c_encoding = c_utf8(enc.get());
    std::string c_errors = c_utf8(err.get());
    Ref codec_info = lookup_text_encoding(c_encoding);
    set_decoder(t, codec_info.get(), c_errors);
    set_encoder(t, codec_info.get(), c_errors);
    codec_info = Ref{};
    tw_store(t, TW_ENCODING, std::move(enc));
    tw_store(t, TW_ERRORS, std::move(err));
    t->errors_c = c_errors;
    fix_encoder_state(t);
}
Ref tw_reconfigure(Obj self, Args a) {
    Obj given[5] = {None(), None(), absent(), None(), None()};
    Ref held;
    if (a.npos != 0 || a.nkw != 0) {
        held = clinic_unpack("reconfigure", {"encoding", "errors", "newline", "line_buffering", "write_through"}, 0, 0, 0, a);
        auto& items = static_cast<List*>(held.get().object())->items;
        for (std::size_t i = 0; i < 5; ++i)
            if (items[i] != absent()) given[i] = items[i];
    }
    Obj encoding = given[0], errors = given[1], newline_obj = given[2];
    auto must_be = [](Obj v, const char* name) {
        if (v != None() && !is_str(v)) raise_new("TypeError", std::string("reconfigure() argument '") + name + "' must be str or None, not " + type_of(v)->name);
    };
    must_be(encoding, "encoding");
    must_be(errors, "errors");
    if (newline_obj != absent()) must_be(newline_obj, "newline");
    TextIOObject* t = tio(self);
    if (!fld(t, TW_DECODED).is_unset() && (encoding != None() || errors != None() || newline_obj != absent()))   // something read
        unsupported("It is not possible to set the encoding or newline of stream after the first read");
    std::optional<std::string> newline;
    if (newline_obj != absent() && newline_obj != None()) {
        newline = c_utf8(newline_obj);
        validate_newline(newline);
    }
    bool line_buffering = optional_bool(given[3], t->line_buffering) != 0;
    bool write_through = optional_bool(given[4], t->write_through) != 0;
    file_flush(self);
    t->b2cratio = 0;
    if (newline_obj != absent()) set_newline(t, newline);
    change_encoding(t, encoding, errors, newline_obj != absent());
    t->line_buffering = line_buffering;
    t->write_through = write_through;
    return none_ref();
}

Ref tw_iternext(Obj self) {                       // textiowrapper_iternext
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    t->telling = false;
    Ref line;
    if (type_of(self) == types().text_io_wrapper_) {   // "Skip method call overhead for speed"
        line = tw_readline(self, t, -1);
    } else {
        line = call_method(self, BELLA_NAME("readline"));
        if (!is_str(line.get())) {
            std::string message = "readline() should have returned a str object, not '" + tp_name_200(line.get()) + "'";
            line = Ref{};
            raise_new("OSError", message);
        }
    }
    if (str_length(line.get()) == 0) {           // the end, or it would have blocked
        line = Ref{};
        tw_clear(t, TW_SNAPSHOT);
        t->telling = t->seekable;
        return Ref{};
    }
    return line;
}
Ref tw_next_slot(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __next__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    Ref v = tw_iternext(self);
    if (!is_end(v)) return v;
    Ref exc = invoke(Obj::of(exception_class("StopIteration")), {});
    raise(exc.get());
}
Ref tw_repr(Obj self, Args a) {                  // textiowrapper_repr, as the slot wrapper __repr__
    if (a.nkw != 0) raise_new("TypeError", "wrapper __repr__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    TextIOObject* t = tio(self);
    std::string type_name = cut_utf8(type_of(self)->name, 100);
    tw_check_initialized(t);
    std::string res = "<" + type_name;
    if (repr_enter(self) > 0) raise_new("RuntimeError", "reentrant call inside " + type_name + ".__repr__");
    ReprGuard guard{self};
    Ref nameobj;
    bool ignored = false;
    try {
        nameobj = optional_getattr(self, BELLA_NAME("name"));
    } catch (const PyError& e) {                 // a ValueError (a detached stream's) is ignored
        if (!isinstance(e.exc.get(), exception_class("ValueError"))) rethrow(e);
        ignored = true;
    }
    if (!ignored && !nameobj.get().is_unset()) {
        Ref shown = repr_of(nameobj.get());
        nameobj = Ref{};
        res += " name=" + name_arg(shown.get())->text;
    }
    Ref modeobj = optional_getattr(self, BELLA_NAME("mode"));
    if (!modeobj.get().is_unset()) {
        Ref shown = repr_of(modeobj.get());
        modeobj = Ref{};
        res += " mode=" + name_arg(shown.get())->text;
    }
    if (fld(t, TW_ENCODING).is_unset()) return str_new(res + " encoding=<NULL>>");   // %R of NULL: a reentrant __init__ cleared it (RL-1186)
    Ref shown = repr_of(fld(t, TW_ENCODING));
    return str_new(res + " encoding=" + name_arg(shown.get())->text + ">");
}
Ref tw_getstate(Obj self, Args a) {              // _PyIOBase_cannot_pickle
    noargs(a, "TextIOWrapper.__getstate__");
    raise_new("TypeError", "cannot pickle '" + cut_utf8(short_type_name(self), 100) + "' instances");
}
Ref tw_name_get(Obj self) { return buffer_getattr(tio(self), BELLA_NAME("name")); }
Ref tw_closed_get(Obj self) { return tw_closed_impl(tio(self)); }
Ref tw_newlines_get(Obj self) {                  // the decoder's newlines, whatever decoder it is; None where it has none
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    if (fld(t, TW_DECODER).is_unset()) return none_ref();
    Ref res = optional_getattr(fld(t, TW_DECODER), BELLA_NAME("newlines"));
    if (res.get().is_unset()) return none_ref();
    return res;
}
Ref tw_errors_get(Obj self) {                    // CHECK_INITIALIZED alone: a detached stream still says
    TextIOObject* t = tio(self);
    tw_check_initialized(t);
    return Ref::share(fld(t, TW_ERRORS));
}
Ref tw_chunk_size_get(Obj self) {
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    return int_from_i64(t->chunk_size);
}
void tw_chunk_size_set(Obj self, Obj value) {
    if (value.is_unset())
        raise_new("AttributeError", "attribute '_CHUNK_SIZE' of '" + cut_utf8(type_of(self)->name, 100) + "' objects cannot be deleted");
    TextIOObject* t = tio(self);
    tw_check_attached(t);
    std::int64_t n = index_value(value, "ValueError");   // PyNumber_AsSsize_t(value, PyExc_ValueError)
    if (n <= 0) raise_new("ValueError", "a strictly positive integer is required");
    t->chunk_size = n;
}
Ref tw_buffer_get(Obj self) { return tw_buffer(tio(self)); }
Ref tw_encoding_get(Obj self) {                  // the member encoding: None where it is NULL
    Obj e = fld(tio(self), TW_ENCODING);
    return e.is_unset() ? none_ref() : Ref::share(e);
}
Ref tw_line_buffering_get(Obj self) { return Ref::steal(boolean(tio(self)->line_buffering)); }
Ref tw_write_through_get(Obj self) { return Ref::steal(boolean(tio(self)->write_through)); }
void readonly_member_set(Obj, Obj) { raise_new("AttributeError", "readonly attribute"); }
Ref tw_finalizing_get(Obj self) { return Ref::steal(boolean(tio(self)->finalizing)); }
void tw_finalizing_set(Obj self, Obj value) {    // a Py_T_BOOL member: True and False alone, never deleted
    if (value.is_unset()) raise_new("TypeError", "can't delete numeric/char attribute");
    if (value != Obj::of(TRUE) && value != Obj::of(FALSE)) raise_new("TypeError", "attribute value type must be bool");
    tio(self)->finalizing = value == Obj::of(TRUE);
}

// ---- the types ----

void put_method(ClassObject* c, const char* name, NativeFn fn) {   // a method descriptor, or the slot wrapper CPython has there
    auto* f = new Builtin(name, fn, Obj{}, Binding::Method);
    f->owner = c;
    if (cpython_attribute_kind(c, name) == "wrapper_descriptor") f->cls = types().wrapper_descriptor;
    f->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(f));
}
void put_getset(ClassObject* c, const char* name, Ref (*get)(Obj)) {
    auto* d = new GetSet(name, c, get, nullptr);
    d->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(d));
}

}  // namespace

IOBaseObject::IOBaseObject(ClassObject* c) : Extensible(Kind::IOBase, types().io_base_, c, true) {}
StringIOObject::StringIOObject(ClassObject* c) : Extensible(Kind::StringIO, types().string_io_, c, true) {}
FileIOObject::FileIOObject(ClassObject* c) : Extensible(Kind::FileIO, types().file_io_, c, true) {}
BufferedObject::BufferedObject(ClassObject* c) : Extensible(Kind::Buffered, buffered_type(c), c, true) {}
BufferedRWPairObject::BufferedRWPairObject(ClassObject* c) : Extensible(Kind::BufferedRWPair, types().buffered_rwpair_, c, true) {}
TextIOObject::TextIOObject(ClassObject* c) : Extensible(Kind::TextIO, types().text_io_wrapper_, c, true) {}
NLDecoderObject::NLDecoderObject(ClassObject* c) : Extensible(Kind::NLDecoder, types().nl_decoder_, c) {}
ClassObject* buffered_type_of(const ClassObject* c) { return buffered_type(c); }

// the nearest of _io's types in the class's MRO: one of the four bases (whose tp_new is object_new), StringIO or FileIO
const ClassObject* nearest_io_type(const ClassObject* c) {
    const Types& t = types();
    for (const ClassObject* k : c->mro)
        if (k == t.string_io_ || k == t.file_io_ || k == t.buffered_reader_ || k == t.buffered_writer_ || k == t.buffered_random_ ||
            k == t.buffered_rwpair_ || k == t.text_io_wrapper_ || k == t.nl_decoder_ || k == t.io_base_ || k == t.raw_io_base_ ||
            k == t.buffered_io_base_ || k == t.text_io_base_) return k;
    return nullptr;
}
bool io_object_new(const ClassObject* c) {
    const ClassObject* k = nearest_io_type(c);
    return k != nullptr && k != types().string_io_ && k != types().file_io_;
}
Object* allocate_instance(ClassObject* c) {
    if (!c->alloc_kind_known) [[unlikely]] {     // asked of the MRO once, until it is replaced (ClassObject::hold_mro)
        c->alloc_kind = nearest_io_type(c);
        c->alloc_kind_known = true;
    }
    const ClassObject* k = c->alloc_kind;
#ifdef BELLA_CHECK_ALLOC_KIND
    if (k != nearest_io_type(c)) throw ModelError("BELLA_CHECK_ALLOC_KIND: class " + c->name + "'s allocation kind is not its MRO's");
#endif
    if (k == nullptr) return new_instance(c);
    if (k == types().string_io_) return new StringIOObject(c);
    if (k == types().file_io_) return new FileIOObject(c);
    if (k == types().buffered_rwpair_) return new BufferedRWPairObject(c);
    if (k == types().buffered_reader_ || k == types().buffered_writer_ || k == types().buffered_random_) return new BufferedObject(c);
    if (k == types().nl_decoder_) return new NLDecoderObject(c);
    if (k == types().text_io_wrapper_) {
        // TextIOWrapper's C fields at their places (TwField): a class that derives from it and from another type with C fields of
        // its own has another layout, which CPython refuses as a lay-out conflict
        static const char* const names[TW_COUNT] = {"buffer", "encoding", "encoder", "decoder", "readnl", "decoded_chars", "pending_bytes",
                                                    "snapshot", "errors", "raw"};
        for (std::uint32_t i = 0; i < TW_COUNT; ++i)
            if (c->hidden_fields.size() <= i || c->hidden_fields[i] != intern(names[i]))
                throw NotImplemented("a class that derives from TextIOWrapper and another type with C fields of its own");
        return new TextIOObject(c);
    }
    return new IOBaseObject(c);
}

Ref iobase_iter(Obj self) {
    check_closed(self);
    return Ref::share(self);
}
Ref iobase_iternext(Obj self) {
    Ref line = call_method(self, BELLA_NAME("readline"));
    if (object_size(line.get()) <= 0) return Ref{};   // an empty line: the end, with nothing raised
    return line;
}

Ref buffered_iternext(Obj self) {                // buffered_iternext, the reader's and the random's
    BufferedObject* b = bf(self);
    bf_check_initialized(b);
    const ClassObject* tp = type_of(self);
    Ref line;
    if (tp == types().buffered_reader_ || tp == types().buffered_random_) {   // "Skip method call overhead for speed"
        line = buffered_readline(self, -1);
    } else {
        line = call_method(self, BELLA_NAME("readline"));
        if (!is_bytes(line.get())) {
            std::string message = "readline() should have returned a bytes object, not '" + tp_name_200(line.get()) + "'";
            line = Ref{};
            raise_new("OSError", message);
        }
    }
    if (octets(line.get()).empty()) return Ref{};   // EOF, or it would have blocked
    return line;
}
Ref buffered_kind_iternext(Obj it) {             // the writer has no tp_iternext of its own: iobase's
    if (buffered_type(type_of(it)) == types().buffered_writer_) return iobase_iternext(it);
    return buffered_iternext(it);
}
Ref stringio_iternext(Obj self) {                // stringio_iternext
    StringIOObject* s = sio(self);
    sio_checks(s);
    Ref line;
    if (type_of(self) == types().string_io_) {   // "Skip method call overhead for speed"
        line = sio_readline(s, -1);
    } else {
        line = call_method(self, BELLA_NAME("readline"));
        if (!is_str(line.get())) {
            std::string message = "readline() should have returned a str object, not '" + tp_name_200(line.get()) + "'";
            line = Ref{};
            raise_new("OSError", message);
        }
    }
    if (static_cast<const Str*>(line.get().object())->length == 0) return Ref{};   // EOF
    return line;
}
Ref textio_iternext(Obj self) { return tw_iternext(self); }
Ref i_io_stringio(Args) { return Ref::share(Obj::of(types().string_io_)); }   // _io.StringIO (D15)
Ref i_io_textio(Args) {                          // _io.TextIOWrapper, _io.IncrementalNewlineDecoder (D15)
    return tuple_new({Obj::of(types().text_io_wrapper_), Obj::of(types().nl_decoder_)});
}

Ref i_io_fileio(Args) { return Ref::share(Obj::of(types().file_io_)); }   // _io.FileIO (D15)
Ref i_io_buffered(Args) {                         // _io.BufferedReader, BufferedWriter, BufferedRandom, BufferedRWPair (D15)
    const Types& t = types();
    return tuple_new({Obj::of(t.buffered_reader_), Obj::of(t.buffered_writer_), Obj::of(t.buffered_random_), Obj::of(t.buffered_rwpair_)});
}
Ref i_io_bases(Args a) {                         // (UnsupportedOperation): the four types
    unsupported_class() = Ref::share(a.pos(0));
    const Types& t = types();
    return tuple_new({Obj::of(t.io_base_), Obj::of(t.raw_io_base_), Obj::of(t.buffered_io_base_), Obj::of(t.text_io_base_)});
}
// bytesio_dealloc and bufferedrwpair_dealloc call no finaliser (RL-585, RL-598, RL-907, RL-1150): the prelude names its classes
Ref i_io_no_finalizer_at_death(Args a) {
    for (std::size_t i = 0; i < a.npos; ++i)
        if (is_kind(a.pos(i), Kind::Class)) static_cast<ClassObject*>(a.pos(i).object())->dealloc_finalizes = false;
    return none_ref();
}

void put_io_bases() {
    Types& t = types();
    destroyer(Kind::IOBase) = [](Object* o) { detail::free_object(static_cast<IOBaseObject*>(o)); };
    detail::traverser(Kind::IOBase) = [](Object*, std::vector<Object*>&) {};   // iobase_traverse: the type and the dict, the header's
    ClassObject* io = t.io_base_;
    // iobase_dealloc: the weak references, then the dict, after a deriving class's slots (subtype_dealloc); the other three
    // bases have it as theirs (RL-1154)
    set_release(io, {intern("__weakref__"), intern("__dict__")});
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"seek", io_seek}, {"tell", io_tell}, {"truncate", io_truncate}, {"flush", io_flush}, {"close", io_close},
             {"seekable", io_seekable}, {"readable", io_readable}, {"writable", io_writable}, {"_checkClosed", io_check_closed},
             {"_checkSeekable", io_check_seekable}, {"_checkReadable", io_check_readable}, {"_checkWritable", io_check_writable},
             {"fileno", io_fileno}, {"isatty", io_isatty}, {"__enter__", io_enter}, {"__exit__", io_exit},
             {"readline", io_readline}, {"readlines", io_readlines}, {"writelines", io_writelines},
             {"__iter__", io_iter_slot}, {"__next__", io_next_slot}, {"__del__", io_del}})
        put_method(io, name, fn);
    put_getset(io, "__dict__", io_dict_get);
    put_getset(io, "closed", io_closed_get);
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"read", raw_read}, {"readall", raw_readall}, {"readinto", raw_readinto}, {"write", raw_write}})
        put_method(t.raw_io_base_, name, fn);
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"detach", buffered_detach}, {"read", buffered_read}, {"read1", buffered_read1}, {"write", buffered_write},
             {"readinto", buffered_readinto}, {"readinto1", buffered_readinto1}})
        put_method(t.buffered_io_base_, name, fn);
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"detach", text_detach}, {"read", text_read}, {"readline", text_readline}, {"write", text_write}})
        put_method(t.text_io_base_, name, fn);
    for (const char* name : {"encoding", "newlines", "errors"}) put_getset(t.text_io_base_, name, text_none);
    ClassObject* sio_type = t.string_io_;
    // stringio_dealloc: its fields and its dict (stringio_clear), then the weak references (iobase_dealloc, the default, clears
    // the weak references first)
    set_release(sio_type, {intern("__dict__"), intern("__weakref__")});
    sio_type->dealloc_finalizes = false;         // stringio_dealloc calls no finaliser (RL-1150)
    destroyer(Kind::StringIO) = [](Object* o) {  // stringio_dealloc: the buffer, then stringio_clear's order
        auto* s = static_cast<StringIOObject*>(o);
        std::u32string().swap(s->buf);
        decref(std::exchange(s->readnl, Obj{}));
        decref(std::exchange(s->writenl, Obj{}));
        decref(std::exchange(s->decoder, Obj{}));
        detail::free_object(s);
    };
    detail::traverser(Kind::StringIO) = [](Object* o, std::vector<Object*>& out) {   // stringio_traverse
        auto* s = static_cast<StringIOObject*>(o);
        detail::visit(s->readnl, out);
        detail::visit(s->writenl, out);
        detail::visit(s->decoder, out);
    };
    {
        auto* f = new Builtin("__new__", sio_new, Obj::of(sio_type), Binding::Function);   // tp_new_wrapper
        f->owner = sio_type;
        f->flags |= IMMORTAL;
        sio_type->attrs.set(intern("__new__"), Obj::of(f));
    }
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"__init__", sio_init_slot}, {"close", sio_close}, {"getvalue", sio_getvalue}, {"read", sio_read},
             {"readline", sio_readline_m}, {"tell", sio_tell}, {"truncate", sio_truncate}, {"seek", sio_seek}, {"write", sio_write},
             {"seekable", sio_seekable}, {"readable", sio_readable}, {"writable", sio_writable}, {"__getstate__", sio_getstate},
             {"__setstate__", sio_setstate}, {"__next__", sio_next_slot}})
        put_method(sio_type, name, fn);
    put_getset(sio_type, "closed", sio_closed_get);
    put_getset(sio_type, "newlines", sio_newlines_get);
    put_getset(sio_type, "line_buffering", sio_line_buffering_get);
    // fileio_dealloc: the finaliser, then the weak references and the dict, as iobase's (the base's order, RL-1154)
    ClassObject* fio_type = t.file_io_;
    destroyer(Kind::FileIO) = [](Object* o) { detail::free_object(static_cast<FileIOObject*>(o)); };
    dealloc_start(Kind::FileIO) = [](Object* o) {   // fileio_dealloc: `self->finalizing = 1` before _PyIOBase_finalize (RL-1180);
        if (o->cls == types().file_io_) static_cast<FileIOObject*>(o)->finalizing = true;   // a subclass's is finalised first
    };
    detail::traverser(Kind::FileIO) = [](Object*, std::vector<Object*>&) {};   // fileio_traverse: the type and the dict, the header's
    {
        auto* f = new Builtin("__new__", fio_new, Obj::of(fio_type), Binding::Function);   // tp_new_wrapper
        f->owner = fio_type;
        f->flags |= IMMORTAL;
        fio_type->attrs.set(intern("__new__"), Obj::of(f));
    }
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"__init__", fio_init_slot}, {"__repr__", fio_repr}, {"read", fio_read}, {"readall", fio_readall}, {"readinto", fio_readinto},
             {"write", fio_write}, {"seek", fio_seek}, {"tell", fio_tell}, {"truncate", fio_truncate}, {"close", fio_close},
             {"seekable", fio_seekable}, {"readable", fio_readable}, {"writable", fio_writable}, {"fileno", fio_fileno},
             {"isatty", fio_isatty}, {"_isatty_open_only", fio_isatty_open_only}, {"_dealloc_warn", fio_dealloc_warn_m},
             {"__getstate__", fio_getstate}})
        put_method(fio_type, name, fn);
    put_getset(fio_type, "closed", fio_closed_get);
    put_getset(fio_type, "closefd", fio_closefd_get);
    put_getset(fio_type, "mode", fio_mode_get);
    put_getset(fio_type, "_blksize", fio_blksize_get);
    {
        auto* d = new GetSet("_finalizing", fio_type, fio_finalizing_get, fio_finalizing_set);   // a member, Py_T_BOOL
        d->deletable = true;
        d->flags |= IMMORTAL;
        fio_type->attrs.set(intern("_finalizing"), Obj::of(d));
    }
    // the buffered types: their C fields `raw` (and the pair's `reader` and `writer`) are hidden fields, at their place in the
    // dealloc's order: the weak references, then them, then the dict (buffered_dealloc, bufferedrwpair_dealloc)
    auto hidden = [](ClassObject* c, std::vector<const char*> names) {
        std::vector<const Str*> fields;
        for (const char* n : names) fields.push_back(intern(n));
        c->slots = fields;
        for (const Str* f : fields) {
            c->hidden.insert(f);
            c->state_index[f] = static_cast<std::uint32_t>(c->hidden_fields.size());
            c->hidden_fields.push_back(f);
        }
        std::vector<const Str*> order{intern("__weakref__")};
        order.insert(order.end(), fields.begin(), fields.end());
        order.push_back(intern("__dict__"));
        set_release(c, std::move(order));
    };
    for (ClassObject* c : {t.buffered_reader_, t.buffered_writer_, t.buffered_random_}) hidden(c, {"raw"});
    hidden(t.buffered_rwpair_, {"reader", "writer"});
    t.buffered_rwpair_->dealloc_finalizes = false;   // bufferedrwpair_dealloc calls no finaliser (RL-907)
    destroyer(Kind::Buffered) = [](Object* o) {  // buffered_dealloc's own part: the buffer
        auto* b = static_cast<BufferedObject*>(o);
        decref(std::exchange(b->buffer, Obj{}));
        detail::free_object(b);
    };
    detail::traverser(Kind::Buffered) = [](Object*, std::vector<Object*>&) {};   // buffered_traverse: raw and the dict, the header's
    detail::clearer(Kind::Buffered) = [](Object* o) { static_cast<BufferedObject*>(o)->ok = 0; };   // buffered_clear: not initialised
    dealloc_start(Kind::Buffered) = [](Object* o) {   // buffered_dealloc's `self->finalizing = 1` (RL-1180)
        const Types& k = types();
        if (o->cls == k.buffered_reader_ || o->cls == k.buffered_writer_ || o->cls == k.buffered_random_)
            static_cast<BufferedObject*>(o)->finalizing = true;
    };
    destroyer(Kind::BufferedRWPair) = [](Object* o) { detail::free_object(static_cast<BufferedRWPairObject*>(o)); };
    detail::traverser(Kind::BufferedRWPair) = [](Object*, std::vector<Object*>&) {};
    // the methods each type's table has (bufferedreader_methods and the others), with the mixin's shared among them
    struct Method {
        const char* name;
        NativeFn fn;
    };
    auto put = [](ClassObject* c, std::initializer_list<Method> methods) {
        for (const Method& m : methods) put_method(c, m.name, m.fn);
        put_getset(c, "closed", bf_closed_get);
        put_getset(c, "name", bf_name_get);
        put_getset(c, "mode", bf_mode_get);
        auto* raw = new GetSet("raw", c, bf_raw_get, bf_raw_set);   // the member raw, Py_READONLY
        raw->deletable = true;
        raw->flags |= IMMORTAL;
        c->attrs.set(intern("raw"), Obj::of(raw));
        auto* fin = new GetSet("_finalizing", c, bf_finalizing_get, bf_finalizing_set);   // a member, Py_T_BOOL
        fin->deletable = true;
        fin->flags |= IMMORTAL;
        c->attrs.set(intern("_finalizing"), Obj::of(fin));
    };
    put(t.buffered_reader_, {{"__init__", bf_reader_init}, {"__repr__", bf_repr}, {"__next__", buffered_next_slot}, {"detach", bf_detach},
                             {"flush", bf_simple_flush}, {"close", bf_close}, {"seekable", bf_seekable}, {"readable", bf_readable},
                             {"fileno", bf_fileno}, {"isatty", bf_isatty}, {"_dealloc_warn", bf_dealloc_warn}, {"read", bf_read},
                             {"peek", bf_peek}, {"read1", bf_read1}, {"readinto", bf_readinto}, {"readinto1", bf_readinto1},
                             {"readline", bf_readline}, {"seek", bf_seek}, {"tell", bf_tell}, {"truncate", bf_truncate},
                             {"__sizeof__", bf_sizeof}, {"__getstate__", bf_getstate}});
    put(t.buffered_writer_, {{"__init__", bf_writer_init}, {"__repr__", bf_repr}, {"close", bf_close}, {"detach", bf_detach},
                             {"seekable", bf_seekable}, {"writable", bf_writable}, {"fileno", bf_fileno}, {"isatty", bf_isatty},
                             {"_dealloc_warn", bf_dealloc_warn}, {"write", bf_write}, {"truncate", bf_truncate}, {"flush", bf_flush},
                             {"seek", bf_seek}, {"tell", bf_tell}, {"__sizeof__", bf_sizeof}, {"__getstate__", bf_getstate}});
    put(t.buffered_random_, {{"__init__", bf_random_init}, {"__repr__", bf_repr}, {"__next__", buffered_next_slot}, {"close", bf_close},
                             {"detach", bf_detach}, {"seekable", bf_seekable}, {"readable", bf_readable}, {"writable", bf_writable},
                             {"fileno", bf_fileno}, {"isatty", bf_isatty}, {"_dealloc_warn", bf_dealloc_warn}, {"flush", bf_flush},
                             {"seek", bf_seek}, {"tell", bf_tell}, {"truncate", bf_truncate}, {"read", bf_read}, {"read1", bf_read1},
                             {"readinto", bf_readinto}, {"readinto1", bf_readinto1}, {"readline", bf_readline}, {"peek", bf_peek},
                             {"write", bf_write}, {"__sizeof__", bf_sizeof}, {"__getstate__", bf_getstate}});
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"__init__", pair_init}, {"read", pair_read}, {"peek", pair_peek}, {"read1", pair_read1}, {"readinto", pair_readinto},
             {"readinto1", pair_readinto1}, {"write", pair_write}, {"flush", pair_flush}, {"readable", pair_readable},
             {"writable", pair_writable}, {"close", pair_close}, {"isatty", pair_isatty}})
        put_method(t.buffered_rwpair_, name, fn);
    put_getset(t.buffered_rwpair_, "closed", pair_closed_get);
    // IncrementalNewlineDecoder: incrementalnewlinedecoder_clear's order, the decoder then errors; no dict or weak references
    // of its own (a deriving class's are let go of first, as subtype_dealloc does)
    destroyer(Kind::NLDecoder) = [](Object* o) {
        auto* d = static_cast<NLDecoderObject*>(o);
        decref(std::exchange(d->decoder, Obj{}));
        decref(std::exchange(d->errors, Obj{}));
        detail::free_object(d);
    };
    detail::traverser(Kind::NLDecoder) = [](Object* o, std::vector<Object*>& out) {   // incrementalnewlinedecoder_traverse
        auto* d = static_cast<NLDecoderObject*>(o);
        detail::visit(d->decoder, out);
        detail::visit(d->errors, out);
    };
    detail::clearer(Kind::NLDecoder) = [](Object* o) {   // incrementalnewlinedecoder_clear: not initialised from here on
        auto* d = static_cast<NLDecoderObject*>(o);
        decref(std::exchange(d->decoder, Obj{}));
        decref(std::exchange(d->errors, Obj{}));
    };
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"__init__", nld_init}, {"decode", nld_decode}, {"getstate", nld_getstate}, {"setstate", nld_setstate}, {"reset", nld_reset}})
        put_method(t.nl_decoder_, name, fn);
    put_getset(t.nl_decoder_, "newlines", nld_newlines_get);
    // TextIOWrapper: its C fields hidden ones in textiowrapper_clear's order (TwField), between the weak references and the dict
    // (textiowrapper_dealloc); the collector's clear says the object is not initialised (textiowrapper_clear)
    ClassObject* tw_type = t.text_io_wrapper_;
    hidden(tw_type, {"buffer", "encoding", "encoder", "decoder", "readnl", "decoded_chars", "pending_bytes", "snapshot", "errors", "raw"});
    for (std::uint32_t i = 0; i < TW_COUNT; ++i)
        if (tw_type->state_index.at(tw_type->hidden_fields[i]) != i) throw std::logic_error("TextIOWrapper's fields out of place");
    destroyer(Kind::TextIO) = [](Object* o) { detail::free_object(static_cast<TextIOObject*>(o)); };
    detail::traverser(Kind::TextIO) = [](Object*, std::vector<Object*>&) {};   // textiowrapper_traverse: its fields, the header's
    detail::clearer(Kind::TextIO) = [](Object* o) { static_cast<TextIOObject*>(o)->ok = 0; };
    dealloc_start(Kind::TextIO) = [](Object* o) {   // textiowrapper_dealloc's `self->finalizing = 1` (RL-1180)
        if (o->cls == types().text_io_wrapper_) static_cast<TextIOObject*>(o)->finalizing = true;
    };
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"__init__", tw_init_slot}, {"__repr__", tw_repr}, {"__next__", tw_next_slot}, {"detach", tw_detach},
             {"reconfigure", tw_reconfigure}, {"write", tw_write}, {"read", tw_read}, {"readline", tw_readline_m}, {"flush", tw_flush},
             {"close", tw_close}, {"fileno", tw_fileno}, {"seekable", tw_seekable}, {"readable", tw_readable}, {"writable", tw_writable},
             {"isatty", tw_isatty}, {"seek", tw_seek}, {"tell", tw_tell}, {"truncate", tw_truncate}, {"__getstate__", tw_getstate}})
        put_method(tw_type, name, fn);
    put_getset(tw_type, "name", tw_name_get);
    put_getset(tw_type, "closed", tw_closed_get);
    put_getset(tw_type, "newlines", tw_newlines_get);
    put_getset(tw_type, "errors", tw_errors_get);
    put_getset(tw_type, "buffer", tw_buffer_get);
    auto settable = [tw_type](const char* name, Ref (*get)(Obj), void (*set)(Obj, Obj)) {
        auto* d = new GetSet(name, tw_type, get, set);
        d->deletable = true;                     // the setter is asked, and says why not
        d->flags |= IMMORTAL;
        tw_type->attrs.set(intern(name), Obj::of(d));
    };
    settable("_CHUNK_SIZE", tw_chunk_size_get, tw_chunk_size_set);
    settable("encoding", tw_encoding_get, readonly_member_set);   // members (Py_READONLY): "readonly attribute"
    settable("line_buffering", tw_line_buffering_get, readonly_member_set);
    settable("write_through", tw_write_through_get, readonly_member_set);
    settable("_finalizing", tw_finalizing_get, tw_finalizing_set);   // a Py_T_BOOL member
}

}  // namespace bella
