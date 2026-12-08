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
    const std::string& n = type_of(v)->name;
    return n.size() > 200 ? n.substr(0, 200) : n;
}
bool is_bytes(Obj v) { return is_kind(v, Kind::Bytes); }   // PyBytes_Check: bytes or a subclass's instance
const std::string& octets(Obj v) { return static_cast<BytesObject*>(v.object())->data; }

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
    raise_new("TypeError", std::string(method) + "() " + argument + " must be read-write bytes-like object, not " + tp_name_200(value));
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
    if (!is_subclass(type_of(s), types().str)) raise_new("TypeError", "write() argument 1 must be str, not " + tp_name_200(s));
    Ref encode = Ref::share(type_lookup(types().str, BELLA_NAME("encode")));   // PyUnicode_AsUTF8AndSize: its UnicodeEncodeError
    Ref utf8 = str_new("utf-8");
    Ref encoded = invoke(encode.get(), {s, utf8.get()});
    if (octets(encoded.get()).find('\0') != std::string::npos) raise_new("ValueError", "embedded null character");
    unsupported("write");
}
Ref text_none(Obj) { return none_ref(); }

// ---- StringIO (stringio.c) ----

Ref& nl_decoder_class() {                        // IncrementalNewlineDecoder: the prelude's class, for now
    static Ref c;
    return c;
}
Ref& nl_decode() {                               // _PyIncrementalNewlineDecoder_decode: the prelude's function
    static Ref f;
    return f;
}

// _PyIO_find_line_ending over the code points [start, end): the length of the first line with its ending, or -1 with `consumed`
// how much holds no ending. The C reads the NUL its caller put at `end`, which decides a '\r' just before it in universal mode
std::int64_t find_line_ending(bool translated, bool universal, std::u32string_view readnl, const char32_t* start, std::int64_t len,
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

// write_str: through the decoder when reading is universal, \n made the stream's newline when it begins with \r, then at the
// position, past the end padded with NULs
void sio_write_str(StringIOObject* s, Obj obj) {
    Ref decoded = s->decoder.is_unset() ? Ref::share(obj) : invoke(nl_decode().get(), {s->decoder, obj, boolean(true)});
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
    with_attribute_storage(self, [&](auto* inst) { has = inst->dict != nullptr || inst->exposed() || !inst->order.empty(); });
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
    if (s->readuniversal) s->decoder = invoke(nl_decoder_class().get(), {None(), boolean(s->readtranslate)}).release();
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
// PyUnicode_FSConverter: the path's octets, a bytes's own or a str's in the file system's encoding, with no NUL
Ref fs_converter(Obj arg) {
    Ref path = fs_path(arg);
    Ref output = is_bytes(path.get()) ? path : fs_encode(path.get());
    path = Ref{};
    if (octets(output.get()).find('\0') != std::string::npos) raise_new("ValueError", "embedded null byte");
    return output;
}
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
// portable_lseek: the position given as a C long long; `seekable` learnt on the first call
Ref portable_lseek(FileIOObject* f, Obj posobj, int whence, bool suppress_pipe_error) {
    std::int64_t pos = posobj.is_unset() ? 0 : c_long(posobj);
    off_t res = ::lseek(f->fd, static_cast<off_t>(pos), whence);
    int err = errno;
    if (f->seekable < 0) f->seekable = res >= 0 ? 1 : 0;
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
    try {                                        // PyLong_AsInt, whose error is cleared: the name is a path then
        fd = c_int(nameobj);
        converted = true;
    } catch (const PyError&) {
        fd = -1;
    }
    if (converted && fd < 0) raise_new("ValueError", "negative file descriptor");
    Ref stringobj;
    if (fd < 0) stringobj = fs_converter(nameobj);
    bool rwa = false, plus = false;
    int flags = 0;
    // the access flags are zeroed where the object is made (fileio_new) and only set here: a second __init__ adds to what the
    // first left, and one whose mode is refused leaves what it set (RL-858)
    auto bad_mode = [] { raise_new("ValueError", "Must have exactly one of create/read/write/append mode and at most one plus"); };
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
    if (f->seekable < 0) {
        try {                                    // portable_lseek sets `seekable`; its error is cleared
            Ref pos = portable_lseek(f, Obj{}, SEEK_CUR, false);
        } catch (const PyError&) {
        }
    }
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

// the nearest of _io's types in the class's MRO: one of the four bases (whose tp_new is object_new), StringIO or FileIO
const ClassObject* nearest_io_type(const ClassObject* c) {
    const Types& t = types();
    for (const ClassObject* k : c->mro)
        if (k == t.string_io_ || k == t.file_io_ || k == t.io_base_ || k == t.raw_io_base_ || k == t.buffered_io_base_ || k == t.text_io_base_) return k;
    return nullptr;
}
bool io_object_new(const ClassObject* c) {
    const ClassObject* k = nearest_io_type(c);
    return k != nullptr && k != types().string_io_ && k != types().file_io_;
}
Object* allocate_instance(ClassObject* c) {
    const ClassObject* k = nearest_io_type(c);
    if (k == nullptr) return new_instance(c);
    if (k == types().string_io_) return new StringIOObject(c);
    if (k == types().file_io_) return new FileIOObject(c);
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
Ref i_io_stringio(Args a) {                      // (IncrementalNewlineDecoder, _nl_decode): the type
    nl_decoder_class() = Ref::share(a.pos(0));
    nl_decode() = Ref::share(a.pos(1));
    return Ref::share(Obj::of(types().string_io_));
}

Ref i_io_fileio(Args) { return Ref::share(Obj::of(types().file_io_)); }   // _io.FileIO (D15)
Ref i_io_fileio_closed(Args a) {                 // _PyFileIO_closed(raw): the descriptor of a FileIO the caller knows it is
    return Ref::steal(boolean(static_cast<FileIOObject*>(a.pos(0).object())->fd < 0));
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
}

}  // namespace bella
