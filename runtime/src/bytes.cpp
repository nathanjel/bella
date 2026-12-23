// bytes and bytearray (Objects/bytesobject.c, bytearrayobject.c, bytes_methods.c, stringlib), the
// codecs between them and str (Objects/unicodeobject.c, Objects/stringlib/codecs.h), and the Unicode
// errors they raise (Objects/exceptions.c).
//
// Phase 1's codecs in the runtime, as CPython has its fast paths: UTF-8, ASCII, Latin-1 and utf-8-sig.
// A name no phase-1 codec answers to is a LookupError (D-20); UTF-16 and UTF-32 are phase 1 and not
// written yet, so they stop by name. `%` comes with str's. A class derived from these two is refused
// until str's and list's are written. The buffer protocol and memoryview are [P2+].
#include <algorithm>
#include <array>
#include <cstring>
#include <optional>
#include <string>

#include "bella/runtime.hpp"

namespace bella {

BytesObject::BytesObject(Kind k, std::string d) : Object(k), data(std::move(d)) {
    cls = k == Kind::Bytes ? types().bytes : types().bytearray;
}

bool is_bytes_like(Obj v) { return is_kind(v, Kind::Bytes) || is_kind(v, Kind::ByteArray); }
std::string& bytes_data(Obj v) { return static_cast<BytesObject*>(v.object())->data; }

// ---- a memoryview's octets (runtime/prelude/memoryview.py; refmodel/objects.py, "Buffers") ----
// A view keeps its hold on the exporter in `_hold` (None once released), where the hold's `_obj` is the exporter and its
// `_data` the bytes or bytearray the octets are in (the exporter itself, or what a view of a view or a BytesIO's buffer
// object has them in), and the items in `_start`, `_step` and `_length`. While the hold lasts a bytearray cannot change its
// size, so a contiguous view's octets can be read where they are for as long as the caller holds the view.
bool is_memoryview(Obj v) { return types().memoryview != nullptr && v.is_object() && type_of(v) == types().memoryview; }
namespace {
struct ViewParts {
    Obj exporter;
    std::int64_t start = 0, step = 1, length = 0;
};
std::int64_t field_int(Obj v, const char* name) {
    Ref f = state_get(v, intern(name));
    std::int64_t out = 0;
    int_fits_i64(f.get(), out);
    return out;
}
ViewParts view_parts(Obj v) {                     // CHECK_RELEASED, and where the items are
    Ref hold = state_get(v, BELLA_NAME("_hold"));
    if (hold.get() == None()) raise_new("ValueError", "operation forbidden on released memoryview object");
    Ref data = state_get(hold.get(), BELLA_NAME("_data"));
    return {data.get(), field_int(v, "_start"), field_int(v, "_step"), field_int(v, "_length")};   // the view holds what they are in
}
}  // namespace
bool view_simple_ok(Obj v) {
    if (state_get(v, BELLA_NAME("_hold")).get() == None()) return false;
    return field_int(v, "_length") == 1 || field_int(v, "_step") == 1;   // MV_C_CONTIGUOUS for one dimension
}
std::string_view simple_view(Obj v) {             // memory_getbuf without PyBUF_STRIDES
    ViewParts p = view_parts(v);
    if (p.length != 1 && p.step != 1) raise_new("BufferError", "memoryview: underlying buffer is not C-contiguous");
    if (p.length == 0) return {};
    return std::string_view(bytes_data(p.exporter)).substr(static_cast<std::size_t>(p.start), static_cast<std::size_t>(p.length));
}
std::string view_copy(Obj v) {                    // PyBuffer_ToContiguous over the view's items
    ViewParts p = view_parts(v);
    const std::string& all = bytes_data(p.exporter);
    std::string out;
    out.reserve(static_cast<std::size_t>(p.length));
    for (std::int64_t i = 0; i < p.length; ++i) out += all[static_cast<std::size_t>(p.start + i * p.step)];
    return out;
}
Ref i_bella_export(Obj, Args a) {
    positional_only(a, "_bella_export", 2, 2);
    if (is_kind(a.pos(0), Kind::ByteArray)) {
        std::int64_t delta = 0;
        int_fits_i64(a.pos(1), delta);
        static_cast<BytesObject*>(a.pos(0).object())->exports += delta;
    }
    return none_ref();
}
Ref i_is_view(Obj, Args a) {
    positional_only(a, "_is_view", 1, 1);
    return Ref::steal(boolean(is_memoryview(a.pos(0))));
}
// (obj, +1 or -1): a Py_buffer of obj taken or let go, as the C's argument parsing takes one and its cleanup lets it go (RL-702):
// a bytearray's count of exports (a resize is refused while it is held), a memoryview's own (a release is refused)
Ref i_buffer_export(Obj, Args a) {
    positional_only(a, "_buffer_export", 2, 2);
    std::int64_t delta = 0;
    int_fits_i64(a.pos(1), delta);
    if (is_kind(a.pos(0), Kind::ByteArray)) static_cast<BytesObject*>(a.pos(0).object())->exports += delta;
    else if (is_memoryview(a.pos(0))) {
        Ref now = state_get(a.pos(0), BELLA_NAME("_exports"));
        std::int64_t n = 0;
        int_fits_i64(now.get(), n);
        Ref next = int_from_i64(n + delta);
        state_set(a.pos(0), BELLA_NAME("_exports"), next.get());
    }
    return none_ref();
}
Ref i_view_ok(Obj, Args a) {
    positional_only(a, "_view_ok", 1, 1);
    return Ref::steal(boolean(is_memoryview(a.pos(0)) && view_simple_ok(a.pos(0))));
}

// _view_target(view[, writable]): PyObject_GetBuffer(view, PyBUF_WRITABLE), or PyBUF_SIMPLE with writable false, as a
// consumer takes it, without the hold (the caller's _buffer_export): (the bytearray, or bytes, the octets are in, the first
// octet, how many) for a view that is not released, has its items next to each other and, asked to, is writable; None where
// memory_getbuf would refuse
Ref i_view_target(Obj, Args a) {
    positional_only(a, "_view_target", 1, 2);
    Obj v = a.pos(0);
    bool writable = a.npos < 2 || truth(a.pos(1));
    if (!is_memoryview(v) || !view_simple_ok(v) || (writable && truth(state_get(v, BELLA_NAME("_readonly")).get()))) return none_ref();
    ViewParts p = view_parts(v);
    if (writable && !is_kind(p.exporter, Kind::ByteArray)) return none_ref();   // a writable view's octets are a bytearray's
    return tuple_new({p.exporter, Obj::small(p.start), Obj::small(p.length)});
}

// _view_of_memory(data, start, length, readonly): PyMemoryView_FromMemory for _io, memoryview.py's own function of that name
Ref& view_of_memory_function() {
    static Ref f;
    return f;
}
Ref i_view_of_memory(Obj, Args a) {
    positional_only(a, "_view_of_memory", 4, 4);
    if (view_of_memory_function().get().is_unset()) throw NotImplemented("_view_of_memory before memoryview.py has run");
    return invoke(view_of_memory_function().get(), {a.pos(0), a.pos(1), a.pos(2), a.pos(3)});
}

// __buffer__ of bytes and bytearray (wrap_buffer, then _PyMemoryView_FromBufferProc with bytes_buffer_getbuffer or
// bytearray_getbuffer): the flags as a C int, PyBuffer_FillInfo's refusals, and a view made as memoryview._from_flags makes
// one (PyObject_GetBuffer's own refusal of PyBUF_READ and PyBUF_WRITE, which it would word with another line, is met first)
namespace {
Ref buffer_m(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __buffer__() takes no keyword arguments");
    if (a.npos != 1) raise_new("TypeError", "__buffer__ expected 1 argument, got " + std::to_string(a.npos));
    Ref index = int_index_of(a.pos(0));          // PyNumber_AsSsize_t(arg, PyExc_OverflowError)
    std::int64_t flags = 0;
    if (!int_fits_i64(index.get(), flags)) raise_new("OverflowError", "cannot fit 'int' into an index-sized integer");
    if (flags > 2147483647 || flags < -2147483648LL) raise_new("OverflowError", "buffer flags out of range");
    if (flags == 0x100 || flags == 0x200) raise_new("SystemError", "Objects/abstract.c:785: bad argument to internal function");
    if ((flags & 1) != 0 && is_kind(self, Kind::Bytes)) raise_new("BufferError", "Object is not writable.");
    Ref from_flags = getattr(Obj::of(types().memoryview), BELLA_NAME("_from_flags"));
    return invoke(from_flags.get(), {self, Obj::small(flags)});
}
// bytearray.__release_buffer__ (wrap_releasebuffer): a view whose buffer is this bytearray's is released. A view keeps the
// identity of the object its buffer is of (`view.obj`) after its release, as `_obj_id`
Ref release_buffer_m(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __release_buffer__() takes no keyword arguments");
    if (a.npos != 1) raise_new("TypeError", "__release_buffer__ expected 1 argument, got " + std::to_string(a.npos));
    Obj view = a.pos(0);
    if (!is_memoryview(view)) raise_new("TypeError", "expected a memoryview object");
    std::int64_t of = 0;
    Ref kept = state_get(view, BELLA_NAME("_obj_id"));
    int_fits_i64(kept.get(), of);
    if (of == 0) return none_ref();              // a view of no object's (PyMemoryView_FromMemory): "Already released, ignore"
    if (of != static_cast<std::int64_t>(reinterpret_cast<std::uintptr_t>(self.object()) >> 1))   // id(self)
        raise_new("ValueError", "memoryview's buffer is not this object");
    if (state_get(view, BELLA_NAME("_hold")).get() == None()) raise_new("ValueError", "memoryview's buffer has already been released");
    Ref release = getattr(view, BELLA_NAME("release"));   // PyObject_CallMethodNoArgs(mview, "release")
    return invoke(release.get(), {});
}
}  // namespace

namespace {
const Str* N(const char* s) { return intern(s); }
bool is_bytearray(Obj v) { return is_kind(v, Kind::ByteArray); }
Ref small(std::int64_t v) { return Ref::steal(Obj::small(v)); }
Ref yes_no(bool b) { return Ref::steal(boolean(b)); }
unsigned char u(char c) { return static_cast<unsigned char>(c); }

Ref new_bytearray(std::string s) { return own(new BytesObject(Kind::ByteArray, std::move(s))); }
bool exact_bytes(Obj v) { return is_kind(v, Kind::Bytes) && !has_attributes(v.object()); }   // PyBytes_CheckExact
Ref make_like(Obj self, std::string_view s) {     // what a method of either returns: its own kind
    return is_bytearray(self) ? new_bytearray(std::string(s)) : bytes_new(s);
}
// return_self: an exact bytes is its own copy; a bytearray never is, nor a subclass's instance (STRINGLIB_CHECK_EXACT)
Ref self_or_copy(Obj self) { return exact_bytes(self) ? Ref::share(self) : make_like(self, bytes_data(self)); }
Ref piece_of(Obj self, std::string_view p) {
    return exact_bytes(self) && p.size() == bytes_data(self).size() ? Ref::share(self) : make_like(self, p);
}

std::string tp_name_100(Obj v) { return name_cut(type_of(v)->name, 100); }   // '%.100s' of the type's name
std::string_view buffer_of(Obj arg) {             // PyObject_GetBuffer
    if (is_bytes_like(arg)) return bytes_data(arg);
    if (is_memoryview(arg)) return simple_view(arg);
    if (!type_lookup(type_of(arg), BELLA_NAME("__buffer__")).is_unset()) throw NotImplemented("[P2+] the buffer protocol (__buffer__)");
    raise_new("TypeError", "a bytes-like object is required, not '" + tp_name_100(arg) + "'");
}
bool has_index(Obj v) {                           // _PyIndex_Check
    return is_int(v) || !type_lookup(type_of(v), BELLA_NAME("__index__")).is_unset();
}
int byte_value(Obj item, const char* message = "byte must be in range(0, 256)") {   // _getbytevalue
    Ref value = int_index_of(item);
    std::int64_t v;
    if (!int_fits_i64(value.get(), v) || v < 0 || v > 255) raise_new("ValueError", message);
    return static_cast<int>(v);
}
std::int64_t slice_arg(Obj v, std::int64_t dflt) {   // _PyEval_SliceIndex
    if (v == None()) return dflt;
    if (!has_index(v)) raise_new("TypeError", "slice indices must be integers or have an __index__ method");
    return clipped_index(v);
}

// ---- the range a find, count or tailmatch works on (ADJUST_INDICES) ----
struct Range2 { std::int64_t start, end; };
// the clinic converts start and end before the function reads the length (RL-1169: an __index__ may change a bytearray)
Range2 adjusted(Obj self, Args a, std::size_t first) {
    std::int64_t start = a.npos > first ? slice_arg(a.pos(first), 0) : 0;
    std::int64_t end = a.npos > first + 1 ? slice_arg(a.pos(first + 1), INT64_MAX) : INT64_MAX;
    auto len = static_cast<std::int64_t>(bytes_data(self).size());
    if (end > len) end = len;
    else if (end < 0) { end += len; if (end < 0) end = 0; }
    if (start < 0) { start += len; if (start < 0) start = 0; }
    return {start, end};
}
// parse_args_finds_byte: bytes-like, or an int that is one byte
std::string sub_argument(Obj arg) {
    if (is_bytes_like(arg)) return bytes_data(arg);
    if (is_memoryview(arg)) return std::string(simple_view(arg));
    if (!type_lookup(type_of(arg), BELLA_NAME("__buffer__")).is_unset()) throw NotImplemented("[P2+] the buffer protocol (__buffer__)");
    if (!has_index(arg))
        raise_new("TypeError", "argument should be integer or bytes-like object, not '" + name_cut(type_of(arg)->name, 200) + "'");
    return std::string(1, static_cast<char>(byte_value(arg)));
}
std::string who(Obj self, const char* method) { return std::string(is_bytearray(self) ? "bytearray." : "bytes.") + method; }
std::int64_t find_in(std::string_view s, const std::string& sub, Range2 r, bool reverse) {
    r.end = std::min(r.end, static_cast<std::int64_t>(s.size()));   // the argument's __index__ ran after the length was read
    if (r.end - r.start < static_cast<std::int64_t>(sub.size())) return -1;
    std::string_view window = s.substr(static_cast<std::size_t>(r.start), static_cast<std::size_t>(r.end - r.start));
    std::size_t at = reverse ? window.rfind(sub) : window.find(sub);
    return at == std::string_view::npos ? -1 : r.start + static_cast<std::int64_t>(at);
}
template <bool reverse>
Ref find_m(Obj self, Args a) {
    clinic(a, reverse ? "rfind" : "find", who(self, reverse ? "rfind" : "find"), 1, 3);
    Range2 r = adjusted(self, a, 1);
    std::string sub = sub_argument(a.pos(0));    // find_internal: parse_args_finds_byte after the clinic's conversions
    return small(find_in(bytes_data(self), sub, r, reverse));
}
template <bool reverse>
Ref index_m(Obj self, Args a) {
    clinic(a, reverse ? "rindex" : "index", who(self, reverse ? "rindex" : "index"), 1, 3);
    Range2 r = adjusted(self, a, 1);
    std::string sub = sub_argument(a.pos(0));
    std::int64_t at = find_in(bytes_data(self), sub, r, reverse);
    if (at < 0) raise_new("ValueError", "subsection not found");
    return small(at);
}
Ref count_m(Obj self, Args a) {
    clinic(a, "count", who(self, "count"), 1, 3);
    Range2 r = adjusted(self, a, 1);
    std::string sub = sub_argument(a.pos(0));
    std::string_view s = bytes_data(self);
    r.end = std::min(r.end, static_cast<std::int64_t>(s.size()));
    if (r.end - r.start < 0) return small(0);
    std::string_view window = s.substr(static_cast<std::size_t>(r.start), static_cast<std::size_t>(r.end - r.start));
    if (sub.empty()) return small(static_cast<std::int64_t>(window.size()) + 1);
    std::int64_t n = 0;
    for (std::size_t at = window.find(sub); at != std::string_view::npos; at = window.find(sub, at + sub.size())) ++n;
    return small(n);
}
bool tail_one(std::string_view s, Obj sub, Range2 r, bool at_end) {
    std::string_view t = buffer_of(sub);
    auto size = static_cast<std::int64_t>(t.size());
    if (r.end - r.start < size || r.start > static_cast<std::int64_t>(s.size())) return false;
    std::int64_t from = at_end ? r.end - size : r.start;
    return s.compare(static_cast<std::size_t>(from), t.size(), t) == 0;
}
template <bool at_end>
Ref tailmatch_m(Obj self, Args a) {               // _Py_bytes_tailmatch
    const char* name = at_end ? "endswith" : "startswith";
    clinic(a, name, who(self, name), 1, 3);
    Range2 r = adjusted(self, a, 1);             // the clinic's conversions, then the octets _Py_bytes_tailmatch is given
    std::string s = bytes_data(self);
    if (is_kind(a.pos(0), Kind::Tuple)) {
        for (Obj sub : static_cast<Tuple*>(a.pos(0).object())->items)
            if (tail_one(s, sub, r, at_end)) return yes_no(true);
        return yes_no(false);
    }
    if (!is_bytes_like(a.pos(0)) && !is_memoryview(a.pos(0)) && type_lookup(type_of(a.pos(0)), BELLA_NAME("__buffer__")).is_unset())
        raise_new("TypeError", std::string(name) + " first arg must be bytes or a tuple of bytes, not " + type_of(a.pos(0))->name);
    return yes_no(tail_one(s, a.pos(0), r, at_end));
}

// ---- case and classes of bytes (Py_ISALPHA and the others: ASCII only) ----
bool is_space(char c) { return c == ' ' || (c >= '\t' && c <= '\r'); }
bool is_lower(char c) { return c >= 'a' && c <= 'z'; }
bool is_upper(char c) { return c >= 'A' && c <= 'Z'; }
bool is_alpha(char c) { return is_lower(c) || is_upper(c); }
bool is_digit(char c) { return c >= '0' && c <= '9'; }
char to_lower(char c) { return is_upper(c) ? static_cast<char>(c + 32) : c; }
char to_upper(char c) { return is_lower(c) ? static_cast<char>(c - 32) : c; }

template <char (*f)(char)>
Ref map_m(Obj self, Args a) {
    noargs(a, who(self, f == to_lower ? "lower" : "upper"));
    std::string out = bytes_data(self);
    for (char& c : out) c = f(c);
    return make_like(self, out);
}
Ref swapcase_m(Obj self, Args a) {
    noargs(a, who(self, "swapcase"));
    std::string out = bytes_data(self);
    for (char& c : out) c = is_lower(c) ? to_upper(c) : to_lower(c);
    return make_like(self, out);
}
Ref capitalize_m(Obj self, Args a) {
    noargs(a, who(self, "capitalize"));
    std::string out = bytes_data(self);
    for (std::size_t i = 0; i < out.size(); ++i) out[i] = i == 0 ? to_upper(out[i]) : to_lower(out[i]);
    return make_like(self, out);
}
Ref title_m(Obj self, Args a) {
    noargs(a, who(self, "title"));
    std::string out = bytes_data(self);
    bool previous_cased = false;
    for (char& c : out) {
        if (is_lower(c) && !previous_cased) c = to_upper(c);
        else if (is_upper(c) && previous_cased) c = to_lower(c);
        previous_cased = is_alpha(c);
    }
    return make_like(self, out);
}
template <bool (*test)(char)>
Ref all_m(Obj self, Args a) {
    noargs(a, who(self, test == is_alpha ? "isalpha" : test == is_digit ? "isdigit" : test == is_space ? "isspace" : "isalnum"));
    const std::string& s = bytes_data(self);
    return yes_no(!s.empty() && std::all_of(s.begin(), s.end(), test));
}
bool is_alnum(char c) { return is_alpha(c) || is_digit(c); }
Ref isascii_m(Obj self, Args a) {
    noargs(a, who(self, "isascii"));
    const std::string& s = bytes_data(self);
    return yes_no(std::all_of(s.begin(), s.end(), [](char c) { return u(c) < 128; }));
}
Ref islower_m(Obj self, Args a) {
    noargs(a, who(self, "islower"));
    const std::string& s = bytes_data(self);
    return yes_no(std::any_of(s.begin(), s.end(), is_lower) && std::none_of(s.begin(), s.end(), is_upper));
}
Ref isupper_m(Obj self, Args a) {
    noargs(a, who(self, "isupper"));
    const std::string& s = bytes_data(self);
    return yes_no(std::any_of(s.begin(), s.end(), is_upper) && std::none_of(s.begin(), s.end(), is_lower));
}
Ref istitle_m(Obj self, Args a) {
    noargs(a, who(self, "istitle"));
    bool cased = false, previous_cased = false;
    for (char c : bytes_data(self)) {
        if (is_upper(c)) {
            if (previous_cased) return yes_no(false);
            previous_cased = cased = true;
        } else if (is_lower(c)) {
            if (!previous_cased) return yes_no(false);
            previous_cased = cased = true;
        } else {
            previous_cased = false;
        }
    }
    return yes_no(cased);
}

// ---- strip, split, partition, join ----
template <int side>                               // 0 left, 1 right, 2 both
Ref strip_m(Obj self, Args a) {
    const char* name = side == 0 ? "lstrip" : side == 1 ? "rstrip" : "strip";
    clinic(a, name, who(self, name), 0, 1);
    const std::string& s = bytes_data(self);
    std::string chars;
    bool whitespace = a.npos == 0 || a.pos(0) == None();
    if (!whitespace) chars = std::string(buffer_of(a.pos(0)));
    auto strip = [&](char c) { return whitespace ? is_space(c) : chars.find(c) != std::string::npos; };
    std::size_t i = 0, j = s.size();
    if (side != 1) while (i < j && strip(s[i])) ++i;
    if (side != 0) while (j > i && strip(s[j - 1])) --j;
    return piece_of(self, std::string_view(s).substr(i, j - i));
}
// sep and maxsplit, by position or by name
void split_args(Obj self, Args a, const char* name, Obj& sep, std::int64_t& maxsplit) {
    (void)self;
    if (a.npos + a.nkw > 2) raise_new("TypeError", std::string(name) + "() takes at most 2 arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    // the clinic's order: every keyword checked first (_PyArg_UnpackKeywords), then the arguments converted (RL-1075)
    Obj given_maxsplit = a.npos > 1 ? a.pos(1) : Obj{};
    sep = a.npos > 0 ? a.pos(0) : None();
    for (std::size_t k = 0; k < a.nkw; ++k) {
        if (kw_is(a.kwnames[k], BELLA_NAME("sep")) && a.npos < 1) sep = a.kw(k);
        else if (kw_is(a.kwnames[k], BELLA_NAME("maxsplit")) && a.npos < 2) given_maxsplit = a.kw(k);
        else unexpected_keyword(std::string(name) + "()", a.kwnames[k], {"sep", "maxsplit"});
    }
    maxsplit = given_maxsplit.is_unset() ? -1 : ssize_arg(given_maxsplit);
    if (maxsplit < 0) maxsplit = INT64_MAX;
}
Ref split_m(Obj self, Args a) {
    Obj sep;
    std::int64_t maxsplit;
    split_args(self, a, "split", sep, maxsplit);
    std::string_view s = bytes_data(self);
    Ref out = list_new({});
    auto add = [&](std::string_view p) { Ref r = piece_of(self, p); list_append(out.get(), r.get()); };
    if (sep == None()) {
        std::size_t i = 0, n = s.size();
        while (maxsplit-- > 0) {
            while (i < n && is_space(s[i])) ++i;
            if (i == n) break;
            std::size_t j = i;
            while (i < n && !is_space(s[i])) ++i;
            add(s.substr(j, i - j));
        }
        if (i < n) {                              // only when maxsplit ran out: the rest as it is, but for its first spaces
            while (i < n && is_space(s[i])) ++i;
            if (i != n) add(s.substr(i));
        }
        return out;
    }
    std::string d(buffer_of(sep));
    if (d.empty()) raise_new("ValueError", "empty separator");
    std::size_t i = 0;
    while (maxsplit-- > 0) {
        std::size_t at = s.find(d, i);
        if (at == std::string_view::npos) break;
        add(s.substr(i, at - i));
        i = at + d.size();
    }
    add(s.substr(i));
    return out;
}
Ref rsplit_m(Obj self, Args a) {
    Obj sep;
    std::int64_t maxsplit;
    split_args(self, a, "rsplit", sep, maxsplit);
    std::string_view s = bytes_data(self);
    std::vector<std::string_view> parts;
    if (sep == None()) {
        std::size_t i = s.size();
        while (maxsplit-- > 0) {
            while (i > 0 && is_space(s[i - 1])) --i;
            if (i == 0) break;
            std::size_t j = i;
            while (i > 0 && !is_space(s[i - 1])) --i;
            parts.push_back(s.substr(i, j - i));
        }
        if (i > 0) {                              // only when maxsplit ran out: the rest as it is, but for its last spaces
            while (i > 0 && is_space(s[i - 1])) --i;
            if (i > 0) parts.push_back(s.substr(0, i));
        }
    } else {
        std::string d(buffer_of(sep));
        if (d.empty()) raise_new("ValueError", "empty separator");
        std::size_t end = s.size();
        while (maxsplit-- > 0) {
            if (end < d.size()) break;
            std::size_t at = s.substr(0, end).rfind(d);
            if (at == std::string_view::npos) break;
            parts.push_back(s.substr(at + d.size(), end - at - d.size()));
            end = at;
        }
        parts.push_back(s.substr(0, end));
    }
    Ref out = list_new({});
    for (auto it = parts.rbegin(); it != parts.rend(); ++it) {
        Ref r = piece_of(self, *it);
        list_append(out.get(), r.get());
    }
    return out;
}
Ref splitlines_m(Obj self, Args a) {
    if (a.npos + a.nkw > 1) raise_new("TypeError", "splitlines() takes at most 1 argument (" + std::to_string(a.npos + a.nkw) + " given)");
    bool keepends = a.npos == 1 && truth(a.pos(0));
    for (std::size_t k = 0; k < a.nkw; ++k) {
        if (kw_is(a.kwnames[k], BELLA_NAME("keepends")) && a.npos == 0) keepends = truth(a.kw(k));
        else unexpected_keyword("splitlines()", a.kwnames[k], {"keepends"});
    }
    std::string_view s = bytes_data(self);
    Ref out = list_new({});
    std::size_t i = 0;
    while (i < s.size()) {
        std::size_t j = i;
        while (i < s.size() && s[i] != '\n' && s[i] != '\r') ++i;
        std::size_t eol = i;
        if (i < s.size()) i += s[i] == '\r' && i + 1 < s.size() && s[i + 1] == '\n' ? 2 : 1;
        Ref r = piece_of(self, s.substr(j, (keepends ? i : eol) - j));
        list_append(out.get(), r.get());
    }
    return out;
}
template <bool reverse>
Ref partition_m(Obj self, Args a) {
    onearg(a, who(self, reverse ? "rpartition" : "partition"));
    // bytearray's copy the separator from a full buffer (_PyByteArray_FromBufferObject), bytes' take a simple one (RL-901)
    std::string d = is_bytearray(self) && is_memoryview(a.pos(0)) ? view_copy(a.pos(0)) : std::string(buffer_of(a.pos(0)));
    if (d.empty()) raise_new("ValueError", "empty separator");
    std::string_view s = bytes_data(self);
    std::size_t at = reverse ? s.rfind(d) : s.find(d);
    Ref empty = make_like(self, "");
    if (at == std::string_view::npos) {
        Ref whole = is_bytearray(self) ? make_like(self, s) : Ref::share(self);   // stringlib_partition: the object itself, a subclass's too
        Ref empty2 = make_like(self, "");
        return reverse ? tuple_new({empty.get(), empty2.get(), whole.get()}) : tuple_new({whole.get(), empty.get(), empty2.get()});
    }
    Ref left = make_like(self, s.substr(0, at));
    Ref mid = is_bytearray(self) ? make_like(self, d) : Ref::share(a.pos(0));   // a bytes hands back the object it was given
    Ref right = make_like(self, s.substr(at + d.size()));
    return tuple_new({left.get(), mid.get(), right.get()});
}
Ref join_m(Obj self, Args a) {                    // stringlib_bytes_join
    onearg(a, who(self, "join"));
    Ref seq;
    if (is_exact_list(a.pos(0)) || is_exact_tuple(a.pos(0))) {   // PySequence_Fast
        seq = Ref::share(a.pos(0));
    } else {
        Ref it;
        try {
            it = iter(a.pos(0));
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
            raise_new("TypeError", "can only join an iterable");
        }
        seq = list_new({});
        list_extend(seq.get(), it.get());
    }
    const auto& items = is_kind(seq.get(), Kind::List) ? static_cast<List*>(seq.get().object())->items : static_cast<Tuple*>(seq.get().object())->items;
    if (items.size() == 1 && !is_bytearray(self) && exact_bytes(items[0])) return Ref::share(items[0]);   // PyBytes_CheckExact
    std::string out;
    const std::string sep = bytes_data(self);
    for (std::size_t i = 0; i < items.size(); ++i) {
        if ((!is_bytes_like(items[i]) && !is_memoryview(items[i]) && type_lookup(type_of(items[i]), BELLA_NAME("__buffer__")).is_unset()) ||
            (is_memoryview(items[i]) && !view_simple_ok(items[i])))
            raise_new("TypeError", "sequence item " + std::to_string(i) + ": expected a bytes-like object, " + name_cut(type_of(items[i])->name, 80) + " found");
        if (i != 0) out += sep;
        out += buffer_of(items[i]);
    }
    return make_like(self, out);
}

// ---- replace, padding, removing, translating ----
Ref replace_m(Obj self, Args a) {                 // stringlib_replace
    if (a.npos < 2) raise_new("TypeError", "replace() takes at least 2 positional arguments (" + std::to_string(a.npos) + " given)");
    if (a.npos + a.nkw > 3) raise_new("TypeError", "replace() takes at most 3 arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    std::int64_t count = a.npos == 3 ? ssize_arg(a.pos(2)) : -1;
    for (std::size_t k = 0; k < a.nkw; ++k) {
        if (kw_is(a.kwnames[k], BELLA_NAME("count")) && a.npos < 3) count = ssize_arg(a.kw(k));
        else unexpected_keyword("replace()", a.kwnames[k], {"count"});
    }
    std::string from(buffer_of(a.pos(0))), to(buffer_of(a.pos(1)));
    std::string_view s = bytes_data(self);
    if (s.size() < from.size() || count == 0 || (from.empty() && to.empty())) return self_or_copy(self);
    if (count < 0) count = INT64_MAX;
    std::string out;
    if (from.empty()) {                           // the new bytes between all the old
        std::size_t i = 0;
        for (; count > 0; --count) {
            out += to;
            if (i == s.size()) { ++i; break; }
            out += s[i++];
        }
        if (i < s.size()) out += s.substr(i);
        return make_like(self, out);
    }
    std::size_t i = 0;
    bool found = false;
    for (; count > 0; --count) {
        std::size_t at = s.find(from, i);
        if (at == std::string_view::npos) break;
        found = true;
        out += s.substr(i, at - i);
        out += to;
        i = at + from.size();
    }
    if (!found) return self_or_copy(self);
    out += s.substr(i);
    return make_like(self, out);
}
char fill_argument(Obj arg, const char* name) {
    if (!is_bytes_like(arg)) raise_new("TypeError", std::string(name) + "() argument 2 must be a byte string of length 1, not " + bad_argument_type(arg));
    if (bytes_data(arg).size() != 1)
        raise_new("TypeError", std::string(name) + "(): argument 2 must be a byte string of length 1, not a " + (is_bytearray(arg) ? "bytearray" : "bytes") +
                                   " object of length " + std::to_string(bytes_data(arg).size()));
    return bytes_data(arg)[0];
}
Ref padded(Obj self, std::int64_t left, std::int64_t right, char fill) {
    std::string out(static_cast<std::size_t>(left), fill);
    out += bytes_data(self);
    out.append(static_cast<std::size_t>(right), fill);
    return make_like(self, out);
}
template <int how>                                // 0 left, 1 right, 2 centre
Ref pad_m(Obj self, Args a) {
    const char* name = how == 0 ? "ljust" : how == 1 ? "rjust" : "center";
    clinic(a, name, who(self, name), 1, 2);
    std::int64_t width = ssize_arg(a.pos(0));
    char fill = a.npos > 1 ? fill_argument(a.pos(1), name) : ' ';
    auto len = static_cast<std::int64_t>(bytes_data(self).size());
    if (width <= len) return self_or_copy(self);
    std::int64_t margin = width - len;
    if (how == 0) return padded(self, 0, margin, fill);
    if (how == 1) return padded(self, margin, 0, fill);
    std::int64_t left = margin / 2 + (margin & width & 1);
    return padded(self, left, margin - left, fill);
}
Ref zfill_m(Obj self, Args a) {
    onearg(a, who(self, "zfill"));
    std::int64_t width = ssize_arg(a.pos(0));
    const std::string& s = bytes_data(self);
    auto fill = width - static_cast<std::int64_t>(s.size());
    if (fill <= 0) return self_or_copy(self);
    std::string out(static_cast<std::size_t>(fill), '0');
    out += s;
    auto at = static_cast<std::size_t>(fill);
    if (at < out.size() && (out[at] == '+' || out[at] == '-')) {
        out[0] = out[at];
        out[at] = '0';
    }
    return make_like(self, out);
}
Ref expandtabs_m(Obj self, Args a) {
    if (a.npos + a.nkw > 1) raise_new("TypeError", "expandtabs() takes at most 1 argument (" + std::to_string(a.npos + a.nkw) + " given)");
    std::int64_t tabsize = a.npos == 1 ? c_int_arg(a.pos(0)) : 8;
    for (std::size_t k = 0; k < a.nkw; ++k) {
        if (kw_is(a.kwnames[k], BELLA_NAME("tabsize")) && a.npos == 0) tabsize = c_int_arg(a.kw(k));
        else unexpected_keyword("expandtabs()", a.kwnames[k], {"tabsize"});
    }
    const std::string& s = bytes_data(self);
    std::string out;
    std::int64_t column = 0;
    for (char c : s) {
        if (c == '\t') {
            if (tabsize > 0) {
                std::int64_t incr = tabsize - (column % tabsize);
                out.append(static_cast<std::size_t>(incr), ' ');
                column += incr;
            }
        } else {
            out += c;
            ++column;
            if (c == '\n' || c == '\r') column = 0;
        }
    }
    return make_like(self, out);
}
Ref removeprefix_m(Obj self, Args a) {
    onearg(a, who(self, "removeprefix"));
    std::string p(buffer_of(a.pos(0)));
    std::string_view s = bytes_data(self);
    if (!p.empty() && s.starts_with(p)) return make_like(self, s.substr(p.size()));
    return self_or_copy(self);
}
Ref removesuffix_m(Obj self, Args a) {
    onearg(a, who(self, "removesuffix"));
    std::string p(buffer_of(a.pos(0)));
    std::string_view s = bytes_data(self);
    if (!p.empty() && s.ends_with(p)) return make_like(self, s.substr(0, s.size() - p.size()));
    return self_or_copy(self);
}
Ref translate_m(Obj self, Args a) {
    if (a.npos < 1) raise_new("TypeError", "translate() takes at least 1 positional argument (" + std::to_string(a.npos) + " given)");
    if (a.npos + a.nkw > 2) raise_new("TypeError", "translate() takes at most 2 arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    Obj del = a.npos == 2 ? a.pos(1) : Obj{};
    for (std::size_t k = 0; k < a.nkw; ++k) {
        if (kw_is(a.kwnames[k], BELLA_NAME("delete")) && a.npos < 2) del = a.kw(k);
        else unexpected_keyword("translate()", a.kwnames[k], {"delete"});
    }
    std::string table;
    bool has_table = a.pos(0) != None();
    if (has_table) {
        table = std::string(buffer_of(a.pos(0)));
        if (table.size() != 256) raise_new("ValueError", "translation table must be 256 characters long");
    }
    std::array<bool, 256> deleted{};
    if (!del.is_unset())
        for (char c : buffer_of(del)) deleted[u(c)] = true;
    std::string out;
    bool changed = false;
    for (char c : bytes_data(self)) {
        if (deleted[u(c)]) { changed = true; continue; }
        char t = has_table ? table[u(c)] : c;
        changed = changed || t != c;
        out += t;
    }
    return changed ? make_like(self, out) : self_or_copy(self);
}
Ref maketrans_m(Obj, Args a) {
    clinic(a, "maketrans", "maketrans", 2, 2);
    std::string from(buffer_of(a.pos(0))), to(buffer_of(a.pos(1)));
    if (from.size() != to.size()) raise_new("ValueError", "maketrans arguments must have same length");
    std::string table(256, '\0');
    for (int i = 0; i < 256; ++i) table[static_cast<std::size_t>(i)] = static_cast<char>(i);
    for (std::size_t i = 0; i < from.size(); ++i) table[u(from[i])] = to[i];
    return bytes_new(table);
}

// ---- hex ----
Ref hex_m(Obj self, Args a) {                     // _Py_strhex_with_sep
    if (a.npos + a.nkw > 2) raise_new("TypeError", "hex() takes at most 2 arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    // _PyArg_UnpackKeywords takes every argument to its place, refusing a keyword it does not know, before the clinic
    // converts bytes_per_sep (RL-924)
    Obj sep = a.npos > 0 ? a.pos(0) : Obj{};
    Obj per_arg = a.npos > 1 ? a.pos(1) : Obj{};
    for (std::size_t k = 0; k < a.nkw; ++k) {
        if (kw_is(a.kwnames[k], BELLA_NAME("sep")) && a.npos < 1) sep = a.kw(k);
        else if (kw_is(a.kwnames[k], BELLA_NAME("bytes_per_sep")) && a.npos < 2) per_arg = a.kw(k);
        else unexpected_keyword("hex()", a.kwnames[k], {"sep", "bytes_per_sep"});
    }
    std::int64_t per = per_arg.is_unset() ? 1 : ssize_arg(per_arg);
    char sep_char = 0;
    bool has_sep = false;                        // no separator: no groups (a NUL one is written, RL-922)
    if (!sep.is_unset()) {
        Ref length = invoke(builtin("len").get(), {sep});   // PyObject_Length, whatever sep is
        if (length.get() != Obj::small(1)) raise_new("ValueError", "sep must be length 1.");
        has_sep = true;
        if (const Str* t = as_str(sep)) {        // what is stored, whatever __len__ said: its kind, one byte a character, and
            if (t->width != 1 || t->at(0) > 127) raise_new("ValueError", "sep must be ASCII.");   // character 0 (its NUL if none)
            sep_char = static_cast<char>(t->at(0));
        } else if (is_kind(sep, Kind::Bytes)) {
            if (u(bytes_data(sep)[0]) > 127) raise_new("ValueError", "sep must be ASCII.");
            sep_char = bytes_data(sep)[0];
        } else {
            raise_new("TypeError", "sep must be str or bytes.");
        }
    }
    const std::string& s = bytes_data(self);
    static const char* digits = "0123456789abcdef";
    std::string out;
    std::int64_t group = per < 0 ? -per : per;
    auto n = static_cast<std::int64_t>(s.size());
    for (std::int64_t i = 0; i < n; ++i) {
        // positive: the groups counted from the right; negative: from the left
        if (i != 0 && has_sep && group != 0 && (per > 0 ? (n - i) % group == 0 : i % group == 0)) out += sep_char;
        out += digits[u(s[static_cast<std::size_t>(i)]) >> 4];
        out += digits[u(s[static_cast<std::size_t>(i)]) & 15];
    }
    return str_new(out);
}
int hex_digit(char32_t c) {
    if (c >= '0' && c <= '9') return static_cast<int>(c - '0');
    if (c >= 'a' && c <= 'f') return static_cast<int>(c - 'a' + 10);
    if (c >= 'A' && c <= 'F') return static_cast<int>(c - 'A' + 10);
    return -1;
}
Ref fromhex_m(Obj cls, Args a) {                  // _PyBytes_FromHex
    onearg(a, static_cast<ClassObject*>(cls.object())->name + ".fromhex");
    std::u32string text;
    if (const Str* t = as_str(a.pos(0))) {
        for (std::size_t i = 0; i < t->length; ++i) text += t->at(i);
    } else if (is_bytes_like(a.pos(0))) {
        for (char c : bytes_data(a.pos(0))) text += static_cast<char32_t>(u(c));
    } else if (is_memoryview(a.pos(0))) {         // PyObject_CheckBuffer, then the simple buffer, whose failure goes on (RL-895)
        for (char c : simple_view(a.pos(0))) text += static_cast<char32_t>(u(c));
    } else {
        raise_new("TypeError", "fromhex() argument must be str or bytes-like, not " + fully_qualified_name(type_of(a.pos(0))));   // %T
    }
    std::string out;
    std::size_t i = 0;
    auto bad = [&](std::size_t at) { raise_new("ValueError", "non-hexadecimal number found in fromhex() arg at position " + std::to_string(at)); };
    while (i < text.size()) {
        if (text[i] < 128 && is_space(static_cast<char>(text[i]))) { ++i; continue; }
        int top = hex_digit(text[i]);
        if (top < 0) bad(i);
        ++i;
        if (i == text.size()) raise_new("ValueError", "fromhex() arg must contain an even number of hexadecimal digits");
        int bottom = hex_digit(text[i]);
        if (bottom < 0) bad(i);
        ++i;
        out += static_cast<char>(top * 16 + bottom);
    }
    if (cls == Obj::of(types().bytearray)) return new_bytearray(out);
    Ref made = bytes_new(out);
    if (cls == Obj::of(types().bytes)) return made;
    return invoke(cls, {made.get()});            // a subclass's: type(result), bytes for bytearray's too (RL-1037)
}

// ---- codecs ----
// The registry is _codecs.py's (Python/codecs.c); these are the hooks it gives the runtime when it has run: _PyCodec_EncodeText,
// _PyCodec_DecodeText, PyCodec_LookupError for a name the codecs here have no code for, and _PyCodec_InitRegistry's end.
enum class Codec { Utf8, Ascii, Latin1, Utf16, Utf32, Registry };
// the shortcuts of PyUnicode_Decode and PyUnicode_AsEncodedString: _Py_normalize_encoding into ten characters, then these names alone
Codec fast_codec(const std::string& name) {
    std::string lower;
    bool punct = false;
    for (char c : name) {
        if (is_alnum(c) || c == '.') {
            if (punct && !lower.empty()) lower += '_';
            punct = false;
            lower += to_lower(c);
            if (lower.size() > 10) return Codec::Registry;
        } else {
            punct = true;
        }
    }
    std::string_view l = lower;
    if (l.starts_with("utf")) {
        l.remove_prefix(3);
        if (l.starts_with("_")) l.remove_prefix(1);
        if (l == "8") return Codec::Utf8;
        if (l == "16") return Codec::Utf16;
        if (l == "32") return Codec::Utf32;
        return Codec::Registry;
    }
    if (l == "ascii" || l == "us_ascii") return Codec::Ascii;
    if (l == "latin1" || l == "latin_1" || l == "iso_8859_1" || l == "iso8859_1") return Codec::Latin1;
    return Codec::Registry;
}
void no_null(const std::string& text) {           // a C string: clinic's str converter
    if (text.find('\0') != std::string::npos) raise_new("ValueError", "embedded null character");
}
[[noreturn]] void unknown_handler(const std::string& errors) {
    if (!codec_hooks().unknown_handler.get().is_unset()) {   // the registry: LookupError, or a handler the program registered
        Ref name = str_new(errors);
        invoke(codec_hooks().unknown_handler.get(), {name.get()});
    }
    raise_new("LookupError", "unknown error handler name '" + errors + "'");
}
void put_utf8(std::string& out, char32_t c) {
    if (c < 0x80) out += static_cast<char>(c);
    else if (c < 0x800) { out += static_cast<char>(0xC0 | (c >> 6)); out += static_cast<char>(0x80 | (c & 63)); }
    else if (c < 0x10000) { out += static_cast<char>(0xE0 | (c >> 12)); out += static_cast<char>(0x80 | ((c >> 6) & 63)); out += static_cast<char>(0x80 | (c & 63)); }
    else { out += static_cast<char>(0xF0 | (c >> 18)); out += static_cast<char>(0x80 | ((c >> 12) & 63)); out += static_cast<char>(0x80 | ((c >> 6) & 63)); out += static_cast<char>(0x80 | (c & 63)); }
}
std::string hex_text(std::uint32_t v, int digits) {
    static const char* d = "0123456789abcdef";
    std::string out;
    for (int i = digits - 1; i >= 0; --i) out += d[(v >> (4 * i)) & 15];
    return out;
}
std::string backslashed(char32_t c) {
    if (c <= 0xFF) return "\\x" + hex_text(c, 2);
    if (c <= 0xFFFF) return "\\u" + hex_text(c, 4);
    return "\\U" + hex_text(c, 8);
}
// One exception a call. A C codec makes its UnicodeError at the first error that goes to the handler's function
// (make_decode_exception, make_encode_exception) and at each later one only moves its start, end and reason: what is
// raised after an error the handler took holds the first error in its args and the last in its attributes (reviews A88
// and A89, RL-1301). The handlers the C applies in the codec's own loop make none
struct FirstError {
    bool seen = false;
    std::size_t start = 0, end = 0;
    const char* reason = "";
    void note(std::size_t from, std::size_t to, const char* why) {
        if (seen) return;
        seen = true;
        start = from;
        end = to;
        reason = why;
    }
};
[[noreturn]] void raise_unicode_error(const char* type, const char* encoding, Obj object, std::size_t start, std::size_t end, const char* reason,
                                      const FirstError* first) {
    const bool earlier = first != nullptr && first->seen;
    Ref enc = str_new(encoding);
    Ref why = str_new(earlier ? first->reason : reason);
    Ref exc = invoke(Obj::of(exception_class(type)),
                     {enc.get(), object, Obj::small(static_cast<std::int64_t>(earlier ? first->start : start)),
                      Obj::small(static_cast<std::int64_t>(earlier ? first->end : end)), why.get()});
    if (earlier) {                               // PyUnicode*Error_SetStart, _SetEnd, _SetReason
        Ref now = str_new(reason);
        set_exception_field(exc.get(), "start", Obj::small(static_cast<std::int64_t>(start)));
        set_exception_field(exc.get(), "end", Obj::small(static_cast<std::int64_t>(end)));
        set_exception_field(exc.get(), "reason", now.get());
    }
    raise(exc.get());
}
[[noreturn]] void raise_encode_error(const char* encoding, Obj text, std::size_t start, std::size_t end, const char* reason,
                                     const FirstError* first = nullptr) {
    raise_unicode_error("UnicodeEncodeError", encoding, text, start, end, reason, first);
}
[[noreturn]] void raise_decode_error(const char* encoding, std::string_view input, std::size_t start, std::size_t end, const char* reason,
                                     const FirstError* first = nullptr) {
    Ref object = bytes_new(input);
    raise_unicode_error("UnicodeDecodeError", encoding, object.get(), start, end, reason, first);
}

// _PyUnicode_GetNameCAPI: the name C API is unicodedata's capsule, which PyCapsule_Import("unicodedata._ucnhash_CAPI") fetches at
// the first use and the interpreter keeps: the module is imported (and stays in sys.modules), its attribute read, and what is
// no capsule refused. A failure leaves nothing kept, so the next use tries again
void unicode_name_capi() {
    static bool kept = false;
    if (kept) return;
    Ref module;
    try {
        Ref name = str_new("unicodedata");
        module = import_module_level(name.get(), Obj{}, Obj{}, Obj{}, 0);   // PyImport_ImportModule
    } catch (PyError&) {                          // whatever it raised: PyErr_Format replaces it
        raise_new("ImportError", "PyCapsule_Import could not import module \"unicodedata\"");
    }
    Ref capsule = getattr(module.get(), BELLA_NAME("_ucnhash_CAPI"));
    if (!capsule_is(capsule.get(), "unicodedata._ucnhash_CAPI"))   // PyCapsule_IsValid: a capsule, and of this name (review A88, RL-1303)
        raise_new("AttributeError", "PyCapsule_Import \"unicodedata._ucnhash_CAPI\" is not valid");
    kept = true;
}

// what a handler writes for [start, end) of an encode, shared by the codecs
void encode_fallback(std::string& out, const Str* s, std::size_t start, std::size_t end, const std::string& errors) {
    if (errors == "backslashreplace") {
        for (std::size_t k = start; k < end; ++k) out += backslashed(s->at(k));
    } else if (errors == "namereplace") {         // PyCodec_NameReplaceErrors: \N{NAME}, or the hex escape for a character without one
        unicode_name_capi();
        std::string name;
        for (std::size_t k = start; k < end; ++k) out += unicode_name(s->at(k), name) ? "\\N{" + name + "}" : backslashed(s->at(k));
    } else {                                      // xmlcharrefreplace
        for (std::size_t k = start; k < end; ++k) out += "&#" + std::to_string(static_cast<std::uint32_t>(s->at(k))) + ";";
    }
}
// unicode_encode_ucs1, for a limit of 128 or 256
std::string encode_ucs1(const Str* s, Obj text, char32_t limit, const std::string& errors) {
    const char* encoding = limit == 128 ? "ascii" : "latin-1";
    const char* reason = limit == 128 ? "ordinal not in range(128)" : "ordinal not in range(256)";
    std::string out;
    std::size_t i = 0, n = s->length;
    while (i < n) {
        char32_t c = s->at(i);
        if (c < limit) { out += static_cast<char>(c); ++i; continue; }
        std::size_t end = i;
        while (end < n && s->at(end) >= limit) ++end;
        if (errors == "replace") out.append(end - i, '?');
        else if (errors == "ignore") { }
        else if (errors == "backslashreplace" || errors == "xmlcharrefreplace" || errors == "namereplace") encode_fallback(out, s, i, end, errors);
        else if (errors == "surrogateescape") {
            std::size_t k = i;
            while (k < end && s->at(k) >= 0xDC80 && s->at(k) <= 0xDCFF) { out += static_cast<char>(s->at(k) - 0xDC00); ++k; }
            if (k < end) raise_encode_error(encoding, text, k, end, reason);
        } else {
            if (errors != "strict" && errors != "surrogatepass") unknown_handler(errors);
            raise_encode_error(encoding, text, i, end, reason);
        }
        i = end;
    }
    return out;
}
std::string encode_utf8(const Str* s, Obj text, const std::string& errors) {
    std::string out;
    std::size_t i = 0, n = s->length;
    auto surrogate = [](char32_t c) { return c >= 0xD800 && c <= 0xDFFF; };
    while (i < n) {
        char32_t c = s->at(i);
        if (!surrogate(c)) { put_utf8(out, c); ++i; continue; }
        std::size_t end = i;
        while (end < n && surrogate(s->at(end))) ++end;
        if (errors == "replace") out.append(end - i, '?');
        else if (errors == "ignore") { }
        else if (errors == "surrogatepass") for (std::size_t k = i; k < end; ++k) put_utf8(out, s->at(k));
        else if (errors == "backslashreplace" || errors == "xmlcharrefreplace" || errors == "namereplace") encode_fallback(out, s, i, end, errors);
        else if (errors == "surrogateescape") {
            std::size_t k = i;
            while (k < end && s->at(k) >= 0xDC80 && s->at(k) <= 0xDCFF) { out += static_cast<char>(s->at(k) - 0xDC00); ++k; }
            if (k < end) raise_encode_error("utf-8", text, k, end, "surrogates not allowed");
        } else {
            if (errors != "strict") unknown_handler(errors);
            raise_encode_error("utf-8", text, i, end, "surrogates not allowed");
        }
        i = end;
    }
    return out;
}
// one sequence of utf8_decode (stringlib/codecs.h): its code point and width, or how it fails
struct Utf8Step { char32_t c = 0; std::size_t width = 0; int error = 0; };   // error: 1 invalid start, 2-4 continuation, 5 end of data
Utf8Step utf8_step(std::string_view s, std::size_t at) {
    auto cont = [](unsigned char x) { return x >= 0x80 && x < 0xC0; };
    unsigned char ch = u(s[at]);
    std::size_t left = s.size() - at;
    auto b = [&](std::size_t k) { return u(s[at + k]); };
    if (ch < 0x80) return {ch, 1, 0};
    if (ch < 0xC2) return {0, 0, 1};
    if (ch < 0xE0) {
        if (left < 2) return {0, 0, 5};
        if (!cont(b(1))) return {0, 0, 2};
        return {static_cast<char32_t>(((ch & 0x1F) << 6) | (b(1) & 0x3F)), 2, 0};
    }
    if (ch < 0xF0) {
        if (left < 3) {
            if (left < 2) return {0, 0, 5};
            unsigned char c2 = b(1);
            if (!cont(c2) || (c2 < 0xA0 ? ch == 0xE0 : ch == 0xED)) return {0, 0, 2};
            return {0, 0, 5};
        }
        unsigned char c2 = b(1), c3 = b(2);
        if (!cont(c2)) return {0, 0, 2};
        if (ch == 0xE0 ? c2 < 0xA0 : (ch == 0xED && c2 >= 0xA0)) return {0, 0, 2};
        if (!cont(c3)) return {0, 0, 3};
        return {static_cast<char32_t>(((ch & 0x0F) << 12) | ((c2 & 0x3F) << 6) | (c3 & 0x3F)), 3, 0};
    }
    if (ch < 0xF5) {
        if (left < 4) {
            if (left < 2) return {0, 0, 5};
            unsigned char c2 = b(1);
            if (!cont(c2) || (c2 < 0x90 ? ch == 0xF0 : ch == 0xF4)) return {0, 0, 2};
            if (left < 3) return {0, 0, 5};
            if (!cont(b(2))) return {0, 0, 3};
            return {0, 0, 5};
        }
        unsigned char c2 = b(1), c3 = b(2), c4 = b(3);
        if (!cont(c2)) return {0, 0, 2};
        if (ch == 0xF0 ? c2 < 0x90 : (ch == 0xF4 && c2 >= 0x90)) return {0, 0, 2};
        if (!cont(c3)) return {0, 0, 3};
        if (!cont(c4)) return {0, 0, 4};
        return {static_cast<char32_t>(((ch & 0x07) << 18) | ((c2 & 0x3F) << 12) | ((c3 & 0x3F) << 6) | (c4 & 0x3F)), 4, 0};
    }
    return {0, 0, 1};
}
// what a handler makes of [start, end) of a decode; the position to go on from
std::size_t decode_fallback(std::u32string& out, std::string_view s, std::size_t start, std::size_t end, const std::string& errors,
                            const char* encoding, const char* reason, FirstError* first = nullptr) {
    if (errors == "ignore") return end;
    if (errors == "replace") { out += U'\xFFFD'; return end; }
    if (errors == "surrogateescape") {           // PyCodec_SurrogateEscapeErrors: at most four bytes, each 0x80 or more
        std::size_t k = start;
        for (; k < end && k - start < 4 && u(s[k]) >= 0x80; ++k) out += static_cast<char32_t>(0xDC00 + u(s[k]));
        if (k == start) raise_decode_error(encoding, s, start, end, reason, first);
        // the UTF-8 and the ASCII decoder escape in their own loops; the others call the handler, with the exception
        if (first != nullptr && std::string_view(encoding) != "utf-8" && std::string_view(encoding) != "ascii") first->note(start, end, reason);
        return k;
    }
    if (errors == "backslashreplace") {
        for (std::size_t k = start; k < end; ++k)
            for (char c : "\\x" + hex_text(u(s[k]), 2)) out += static_cast<char32_t>(u(c));
        return end;
    }
    if (errors == "surrogatepass" && std::string_view(encoding) == "utf-8" && s.size() - start >= 3 && u(s[start]) == 0xED &&
        u(s[start + 1]) >= 0xA0 && u(s[start + 1]) <= 0xBF && u(s[start + 2]) >= 0x80 && u(s[start + 2]) <= 0xBF) {
        out += static_cast<char32_t>(((u(s[start]) & 0x0F) << 12) | ((u(s[start + 1]) & 0x3F) << 6) | (u(s[start + 2]) & 0x3F));
        if (first != nullptr) first->note(start, end, reason);
        return start + 3;
    }
    if (errors == "surrogatepass") {             // PyCodec_SurrogatePassErrors: one surrogate, in the order the codec's name gives
        std::string_view name(encoding);
        std::size_t width = name.starts_with("utf-32") ? 4 : name.starts_with("utf-16") ? 2 : 0;
        if (width != 0 && s.size() - start >= width) {
            bool little = name.ends_with("-le");
            std::uint32_t ch = 0;
            for (std::size_t k = 0; k < width; ++k) ch |= static_cast<std::uint32_t>(u(s[start + k])) << (8 * (little ? k : width - 1 - k));
            if (ch >= 0xD800 && ch <= 0xDFFF) {
                out += static_cast<char32_t>(ch);
                if (first != nullptr) first->note(start, end, reason);
                return start + width;
            }
        }
    }
    if (errors == "xmlcharrefreplace" || errors == "namereplace") raise_new("TypeError", "don't know how to handle UnicodeDecodeError in error callback");
    if (errors != "strict" && errors != "surrogatepass") unknown_handler(errors);
    raise_decode_error(encoding, s, start, end, reason, first);
}
Ref decode_utf8(std::string_view s, const std::string& errors, std::size_t* consumed = nullptr) {
    FirstError first;
    std::u32string out;
    std::size_t i = 0;
    while (i < s.size()) {
        Utf8Step step = utf8_step(s, i);
        if (step.error == 0) { out += step.c; i += step.width; continue; }
        if (consumed != nullptr) {                // PyUnicode_DecodeUTF8Stateful: a sequence the data ends inside waits for more, a truncated surrogate too
            if (step.error == 5) break;
            if (step.error == 2 && u(s[i]) == 0xED && s.size() - i == 2 && u(s[i + 1]) >= 0xA0 && u(s[i + 1]) <= 0xBF) break;
        }
        std::size_t end = step.error == 5 ? s.size() : step.error == 1 ? i + 1 : i + static_cast<std::size_t>(step.error) - 1;
        const char* reason = step.error == 5 ? "unexpected end of data" : step.error == 1 ? "invalid start byte" : "invalid continuation byte";
        i = decode_fallback(out, s, i, end, errors, "utf-8", reason, &first);
    }
    if (consumed != nullptr) *consumed = i;
    return str_from_codepoints(out);
}
// UTF-16 and UTF-32 (Objects/unicodeobject.c: _PyUnicode_EncodeUTF16 and 32, PyUnicode_DecodeUTF16Stateful and 32; stringlib's
// utf16_decode). byteorder: 0 the native order with a byte order mark, which the encoder writes and the decoder reads to choose
// the order; below 0 little-endian, above 0 big-endian. This host is little-endian, as the reference's build is.
namespace {
bool is_surrogate(std::uint32_t c) { return c >= 0xD800 && c <= 0xDFFF; }
void put_unit(std::string& out, std::uint32_t unit, std::size_t width, bool little) {
    for (std::size_t k = 0; k < width; ++k) out += static_cast<char>((unit >> (8 * (little ? k : width - 1 - k))) & 0xFF);
}
std::uint32_t read_unit(std::string_view s, std::size_t at, std::size_t width, bool little) {
    std::uint32_t v = 0;
    for (std::size_t k = 0; k < width; ++k) v |= static_cast<std::uint32_t>(u(s[at + k])) << (8 * (little ? k : width - 1 - k));
    return v;
}
}  // namespace
// the encoders call the handler for one character at a time, (pos, pos + 1), with "surrogates not allowed": bytes it gives must be
// whole units, text must be ASCII (each character a unit of the stream's order), or the encoder raises for that character
std::string encode_utf_wide(const Str* s, Obj text, const std::string& errors, int byteorder, std::size_t width) {
    bool little = byteorder <= 0;
    std::string name = width == 2 ? (byteorder < 0 ? "utf-16-le" : byteorder > 0 ? "utf-16-be" : "utf-16")
                                  : (byteorder == -1 ? "utf-32-le" : byteorder == 1 ? "utf-32-be" : "utf-32");
    std::string out;
    if (byteorder == 0) put_unit(out, 0xFEFF, width, little);
    for (std::size_t i = 0, n = s->length; i < n; ++i) {
        std::uint32_t c = s->at(i);
        if (!is_surrogate(c)) {
            if (width == 2 && c >= 0x10000) {
                put_unit(out, 0xD800 | ((c - 0x10000) >> 10), 2, little);
                put_unit(out, 0xDC00 | ((c - 0x10000) & 0x3FF), 2, little);
            } else {
                put_unit(out, c, width, little);
            }
            continue;
        }
        if (errors == "ignore") continue;
        if (errors == "replace") { put_unit(out, '?', width, little); continue; }
        if (errors == "backslashreplace" || errors == "xmlcharrefreplace" || errors == "namereplace") {
            std::string rep;
            encode_fallback(rep, s, i, i + 1, errors);
            for (char ch : rep) put_unit(out, u(ch), width, little);
            continue;
        }
        if (errors == "surrogatepass") {          // the handler's bytes are in the order of the codec's name ("utf-32": the native one)
            std::string_view n(name);
            put_unit(out, c, width, n.ends_with("-be") ? false : true);
            continue;
        }
        // surrogateescape gives one byte, no whole unit (or refuses a surrogate below U+DC80 with the same exception); strict raises
        if (errors != "strict" && errors != "surrogateescape") unknown_handler(errors);
        raise_encode_error(name.c_str(), text, i, i + 1, "surrogates not allowed");
    }
    return out;
}
Ref decode_utf16(std::string_view s, const std::string& errors, int* byteorder, std::size_t* consumed) {
    FirstError first;
    std::size_t q = 0, e = s.size();
    int bo = byteorder != nullptr ? *byteorder : 0;
    if (bo == 0 && e >= 2) {                      // a leading byte order mark decides the order, and is skipped
        std::uint32_t bom = (static_cast<std::uint32_t>(u(s[1])) << 8) | u(s[0]);
        if (bom == 0xFEFF) { q = 2; bo = -1; }
        else if (bom == 0xFFFE) { q = 2; bo = 1; }
        if (byteorder != nullptr) *byteorder = bo;
    }
    if (q == e) {
        if (consumed != nullptr) *consumed = e;
        return str_new("");
    }
    bool little = bo <= 0;
    const char* encoding = little ? "utf-16-le" : "utf-16-be";
    std::u32string out;
    for (;;) {
        int code = 0;                             // utf16_decode: 0 fewer than two bytes left, 1 a high surrogate at the end,
        while (e - q >= 2) {                      // 2 a low surrogate first, 3 a high one not followed by a low one
            std::uint32_t ch = read_unit(s, q, 2, little);
            q += 2;
            if (!is_surrogate(ch)) { out += static_cast<char32_t>(ch); continue; }
            if (ch >= 0xDC00) { code = 2; break; }
            if (e - q < 2) { code = 1; break; }
            std::uint32_t ch2 = read_unit(s, q, 2, little);
            q += 2;
            if (ch2 < 0xDC00 || ch2 > 0xDFFF) { code = 3; break; }
            out += static_cast<char32_t>(0x10000 + (((ch & 0x3FF) << 10) | (ch2 & 0x3FF)));
        }
        std::size_t start = 0, end = 0;
        const char* reason = nullptr;
        if (code == 0) {
            if (q == e || consumed != nullptr) break;
            reason = "truncated data", start = q, end = e;
        } else if (code == 1) {
            q -= 2;
            if (consumed != nullptr) break;
            reason = "unexpected end of data", start = q, end = e;
        } else if (code == 2) {
            reason = "illegal encoding", start = q - 2, end = start + 2;
        } else {
            reason = "illegal UTF-16 surrogate", start = q - 4, end = start + 2;
        }
        q = decode_fallback(out, s, start, end, errors, encoding, reason, &first);
    }
    if (consumed != nullptr) *consumed = q;
    return str_from_codepoints(out);
}
Ref decode_utf32(std::string_view s, const std::string& errors, int* byteorder, std::size_t* consumed) {
    FirstError first;
    std::size_t q = 0, e = s.size();
    int bo = byteorder != nullptr ? *byteorder : 0;
    if (bo == 0 && e >= 4) {
        std::uint32_t bom = read_unit(s, 0, 4, true);
        if (bom == 0x0000FEFF) { bo = -1; q = 4; }
        else if (bom == 0xFFFE0000) { bo = 1; q = 4; }
        if (byteorder != nullptr) *byteorder = bo;
    }
    if (q == e) {
        if (consumed != nullptr) *consumed = e;
        return str_new("");
    }
    bool little = bo <= 0;
    const char* encoding = little ? "utf-32-le" : "utf-32-be";
    std::u32string out;
    for (;;) {
        const char* reason = nullptr;
        std::size_t start = 0, end = 0;
        while (e - q >= 4) {
            std::uint32_t ch = read_unit(s, q, 4, little);
            if (is_surrogate(ch)) { reason = "code point in surrogate code point range(0xd800, 0xe000)", start = q, end = q + 4; break; }
            if (ch >= 0x110000) { reason = "code point not in range(0x110000)", start = q, end = q + 4; break; }
            out += static_cast<char32_t>(ch);
            q += 4;
        }
        if (reason == nullptr) {
            if (q == e || consumed != nullptr) break;
            reason = "truncated data", start = q, end = e;
        }
        q = decode_fallback(out, s, start, end, errors, encoding, reason, &first);
    }
    if (consumed != nullptr) *consumed = q;
    return str_from_codepoints(out);
}
Ref decode_ascii(std::string_view s, const std::string& errors) {
    std::u32string out;
    std::size_t i = 0;
    while (i < s.size()) {
        if (u(s[i]) < 128) { out += static_cast<char32_t>(u(s[i])); ++i; continue; }
        i = decode_fallback(out, s, i, i + 1, errors, "ascii", "ordinal not in range(128)");
    }
    return str_from_codepoints(out);
}
Ref decode_latin1(std::string_view s) {
    std::u32string out;
    for (char c : s) out += static_cast<char32_t>(u(c));
    return str_from_codepoints(out);
}
// The escape codecs (C-7-109), each from its C. unicode_escape: _PyUnicode_DecodeUnicodeEscapeInternal2 with the warning of
// _PyUnicode_DecodeUnicodeEscapeStateful, and PyUnicode_AsUnicodeEscapeString; raw_unicode_escape:
// _PyUnicode_DecodeRawUnicodeEscapeStateful and PyUnicode_AsRawUnicodeEscapeString (Objects/unicodeobject.c); a bytes literal's
// body: _PyBytes_DecodeEscape2 with PyBytes_DecodeEscape's warning (Objects/bytesobject.c) and _codecs_escape_encode_impl
// (Modules/_codecsmodule.c). The C's size tests before it allocates (a str or bytes past a tenth or a quarter of the address
// space) have no object to meet here.
// The warning for the first escape the language does not have, given once the whole was read: %o of an octal past 0377, %c of
// any other, which is the character of that code point
void warn_invalid_escape(int first, bool of_bytes) {
    if (first == -1) return;
    std::string message = of_bytes ? "b\"\\" : "\"\\";
    if (first > 0xff) {
        char digits[16];
        std::snprintf(digits, sizeof digits, "%o", static_cast<unsigned>(first));
        message += digits;
        message += "\" is an invalid octal escape sequence. Such sequences will not work in the future. ";
    } else {
        put_utf8(message, static_cast<char32_t>(first));
        message += "\" is an invalid escape sequence. Such sequences will not work in the future. ";
    }
    warn_ex("DeprecationWarning", message);
}
// consumed, where given, is the stateful form: an escape the data ends inside waits for more, and where it starts is how much
// was consumed (the caller sets the whole length first, as _codecs_unicode_escape_decode_impl does)
Ref decode_unicode_escape(std::string_view data, const std::string& errors, std::size_t* consumed) {
    enum class How { Error, Incomplete };
    std::u32string out;
    int first_invalid = -1;
    const std::size_t end = data.size();
    std::size_t s = 0;
    while (s < end) {
        unsigned char c = u(data[s++]);
        if (c != '\\') {                          /* Non-escape characters are interpreted as Unicode ordinals */
            out += static_cast<char32_t>(c);
            continue;
        }
        const std::size_t startinpos = s - 1;
        const char* message = "\\ at end of string";
        How how = How::Incomplete;
        if (s < end) {
            std::uint32_t ch = 0;
            int count = 0;
            how = How::Error;
            c = u(data[s++]);
            switch (c) {
                case '\n': continue;
                case '\\': out += U'\\'; continue;
                case '\'': out += U'\''; continue;
                case '\"': out += U'\"'; continue;
                case 'b': out += U'\b'; continue;
                case 'f': out += U'\014'; continue;   /* FF */
                case 't': out += U'\t'; continue;
                case 'n': out += U'\n'; continue;
                case 'r': out += U'\r'; continue;
                case 'v': out += U'\013'; continue;   /* VT */
                case 'a': out += U'\007'; continue;   /* BEL, not classic C */
                case '0': case '1': case '2': case '3': case '4': case '5': case '6': case '7':   /* \OOO (octal) escapes */
                    ch = c - '0';
                    if (s < end && '0' <= data[s] && data[s] <= '7') {
                        ch = (ch << 3) + static_cast<std::uint32_t>(data[s++] - '0');
                        if (s < end && '0' <= data[s] && data[s] <= '7') ch = (ch << 3) + static_cast<std::uint32_t>(data[s++] - '0');
                    }
                    if (ch > 0377 && first_invalid == -1) first_invalid = static_cast<int>(ch);
                    out += static_cast<char32_t>(ch);
                    continue;
                case 'x': count = 2; message = "truncated \\xXX escape"; break;
                case 'u': count = 4; message = "truncated \\uXXXX escape"; break;
                case 'U': count = 8; message = "truncated \\UXXXXXXXX escape"; break;
                case 'N': {                       /* \N{name} */
                    try {
                        unicode_name_capi();
                    } catch (PyError&) {
                        raise_new("UnicodeError", "\\N escapes not supported (can't load unicodedata module)");
                    }
                    message = "malformed \\N character escape";
                    if (s >= end) { how = How::Incomplete; break; }
                    if (data[s] == '{') {
                        const std::size_t start = ++s;
                        while (s < end && data[s] != '}') s++;   /* look for the closing brace */
                        if (s >= end) { how = How::Incomplete; break; }
                        const std::size_t namelen = s - start;
                        if (namelen) {            /* found a name.  look it up in the unicode database */
                            s++;
                            std::uint32_t found = 0xffffffff;
                            if (unicode_code(data.substr(start, namelen), found)) {
                                out += static_cast<char32_t>(found);
                                continue;
                            }
                            message = "unknown Unicode character name";
                        }
                    }
                    break;
                }
                default:
                    if (first_invalid == -1) first_invalid = c;
                    out += U'\\';
                    out += static_cast<char32_t>(c);
                    continue;
            }
            if (count != 0) {                     /* hexescape */
                bool whole = true;
                for (ch = 0; count; ++s, --count) {
                    if (s >= end) { how = How::Incomplete; whole = false; break; }
                    c = u(data[s]);
                    ch <<= 4;
                    if (c >= '0' && c <= '9') ch += c - '0';
                    else if (c >= 'a' && c <= 'f') ch += c - ('a' - 10);
                    else if (c >= 'A' && c <= 'F') ch += c - ('A' - 10);
                    else { whole = false; break; }
                }
                if (whole) {                      /* when we get here, ch is a 32-bit unicode character */
                    if (ch <= 0x10FFFF) {
                        out += static_cast<char32_t>(ch);
                        continue;
                    }
                    message = "illegal Unicode character";
                }
            }
        }
        if (how == How::Incomplete && consumed != nullptr) {
            *consumed = startinpos;
            break;
        }
        s = decode_fallback(out, data, startinpos, s, errors, "unicodeescape", message);
    }
    Ref text = str_from_codepoints(out);
    warn_invalid_escape(first_invalid, false);
    return text;
}
std::string encode_unicode_escape(const Str* text) {
    std::string out;
    for (std::size_t i = 0, n = text->length; i < n; ++i) {
        std::uint32_t ch = text->at(i);
        if (ch < 0x100) {                         /* U+0000-U+00ff range */
            if (ch >= ' ' && ch < 127) {
                if (ch != '\\') out += static_cast<char>(ch);   /* Copy printable US ASCII as-is */
                else out += "\\\\";               /* Escape backslashes */
            }
            else if (ch == '\t') out += "\\t";    /* Map special whitespace to '\t', \n', '\r' */
            else if (ch == '\n') out += "\\n";
            else if (ch == '\r') out += "\\r";
            else out += "\\x" + hex_text(ch, 2);  /* Map non-printable US ASCII and 8-bit characters to '\xHH' */
        }
        else if (ch < 0x10000) out += "\\u" + hex_text(ch, 4);   /* U+0100-U+ffff range: Map 16-bit characters to '\uHHHH' */
        else out += "\\U" + hex_text(ch, 8);      /* U+010000-U+10ffff range: Map 21-bit characters to '\U00HHHHHH' */
    }
    return out;
}
Ref decode_raw_unicode_escape(std::string_view data, const std::string& errors, std::size_t* consumed) {
    std::u32string out;
    const std::size_t end = data.size();
    std::size_t s = 0;
    while (s < end) {
        unsigned char c = u(data[s++]);
        if (c != '\\' || (s >= end && consumed == nullptr)) {   /* Non-escape characters are interpreted as Unicode ordinals */
            out += static_cast<char32_t>(c);
            continue;
        }
        const std::size_t startinpos = s - 1;
        const char* message = "\\ at end of string";
        bool incomplete = true;
        if (s < end) {                            /* \ - Escapes */
            std::uint32_t ch = 0;
            int count;
            c = u(data[s++]);
            if (c == 'u') {
                count = 4;
                message = "truncated \\uXXXX escape";
            } else if (c == 'U') {
                count = 8;
                message = "truncated \\UXXXXXXXX escape";
            } else {
                out += U'\\';
                out += static_cast<char32_t>(c);
                continue;
            }
            bool whole = true;
            incomplete = false;
            for (; count; ++s, --count) {         /* \uHHHH with 4 hex digits, \U00HHHHHH with 8 */
                if (s >= end) { incomplete = true; whole = false; break; }
                c = u(data[s]);
                ch <<= 4;
                if (c >= '0' && c <= '9') ch += c - '0';
                else if (c >= 'a' && c <= 'f') ch += c - ('a' - 10);
                else if (c >= 'A' && c <= 'F') ch += c - ('A' - 10);
                else { whole = false; break; }
            }
            if (whole) {
                if (ch <= 0x10FFFF) {
                    out += static_cast<char32_t>(ch);
                    continue;
                }
                message = "\\Uxxxxxxxx out of range";
            }
        }
        if (incomplete && consumed != nullptr) {
            *consumed = startinpos;
            break;
        }
        s = decode_fallback(out, data, startinpos, s, errors, "rawunicodeescape", message);
    }
    return str_from_codepoints(out);
}
std::string encode_raw_unicode_escape(const Str* text) {
    std::string out;
    for (std::size_t pos = 0, n = text->length; pos < n; ++pos) {
        std::uint32_t ch = text->at(pos);
        if (ch < 0x100) out += static_cast<char>(ch);             /* U+0000-U+00ff range: Copy 8-bit characters as-is */
        else if (ch < 0x10000) out += "\\u" + hex_text(ch, 4);    /* U+0100-U+ffff range: Map 16-bit characters to '\uHHHH' */
        else out += "\\U" + hex_text(ch, 8);      /* U+010000-U+10ffff range: Map 32-bit characters to '\U00HHHHHH' */
    }
    return out;
}
int hex_digit_value(char c) {                     // _PyLong_DigitValue below 16: a hexadecimal digit's value, 37 for any other character
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return 37;
}
std::string decode_bytes_escape(std::string_view data, const std::string* errors) {   /* Unescape a backslash-escaped string. */
    std::string out;
    int first_invalid = -1;
    const std::size_t end = data.size();
    std::size_t s = 0;
    while (s < end) {
        if (data[s] != '\\') {
            out += data[s++];
            continue;
        }
        s++;
        if (s == end) raise_new("ValueError", "Trailing \\ in string");
        switch (data[s++]) {
            case '\n': break;
            case '\\': out += '\\'; break;
            case '\'': out += '\''; break;
            case '\"': out += '\"'; break;
            case 'b': out += '\b'; break;
            case 'f': out += '\014'; break;       /* FF */
            case 't': out += '\t'; break;
            case 'n': out += '\n'; break;
            case 'r': out += '\r'; break;
            case 'v': out += '\013'; break;       /* VT */
            case 'a': out += '\007'; break;       /* BEL, not classic C */
            case '0': case '1': case '2': case '3': case '4': case '5': case '6': case '7': {
                int c = data[s - 1] - '0';
                if (s < end && '0' <= data[s] && data[s] <= '7') {
                    c = (c << 3) + data[s++] - '0';
                    if (s < end && '0' <= data[s] && data[s] <= '7') c = (c << 3) + data[s++] - '0';
                }
                if (c > 0377 && first_invalid == -1) first_invalid = c;
                out += static_cast<char>(c);
                break;
            }
            case 'x':
                if (s + 1 < end) {
                    int digit1 = hex_digit_value(data[s]), digit2 = hex_digit_value(data[s + 1]);
                    if (digit1 < 16 && digit2 < 16) {
                        out += static_cast<char>((digit1 << 4) + digit2);
                        s += 2;
                        break;
                    }
                }
                /* invalid hexadecimal digits */
                if (errors == nullptr || *errors == "strict") raise_new("ValueError", "invalid \\x escape at position " + std::to_string(s - 2));
                if (*errors == "replace") out += '?';
                else if (*errors == "ignore") { }   /* do nothing */
                else {                            // %.400s: the first 400 bytes, read as UTF-8 with what is cut replaced
                    Ref cut = decode_utf8(std::string_view(*errors).substr(0, 400), "replace");
                    raise_new("ValueError", "decoding error; unknown error handling code: " + as_str(cut.get())->text);
                }
                if (s < end && hex_digit_value(data[s]) < 16) s++;   /* skip \x and a hexdigit */
                break;
            default:
                if (first_invalid == -1) first_invalid = u(data[s - 1]);
                out += '\\';
                s--;
        }
    }
    warn_invalid_escape(first_invalid, true);
    return out;
}
std::string encode_bytes_escape(std::string_view data) {
    std::string out;
    for (char byte : data) {
        unsigned char c = u(byte);
        if (c == '\'' || c == '\\') { out += '\\'; out += byte; }
        else if (c == '\t') out += "\\t";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c < ' ' || c >= 0x7f) out += "\\x" + hex_text(c, 2);
        else out += byte;
    }
    return out;
}
// The character-map codec (C-7-110), each function from its C in Objects/unicodeobject.c. What charmap_build makes of a table is
// one of CPython's two: a dict from each character to its place, or the encoding map, a trie of three levels over the first
// plane's characters. The map travels as struct encoding_map lays it out: level1 (32 bytes), then level2 (16 for each of
// count2) and level3 (128 for each of count3); the prelude's EncodingMap holds the bytes and the two counts
Ref charmap_build(const Str* string) {           // PyUnicode_BuildEncodingMap past its test of the argument
    const int length = static_cast<int>(std::min<std::size_t>(string->length, 256));
    unsigned char level1[32];
    unsigned char level2[512];
    int count2 = 0, count3 = 0;
    bool need_dict = false;
    std::memset(level1, 0xFF, sizeof level1);
    std::memset(level2, 0xFF, sizeof level2);
    /* If there isn't a one-to-one mapping of NULL to \0, or if there are non-BMP characters, we need to use a mapping dictionary. */
    if (string->at(0) != 0) need_dict = true;
    for (int i = 1; i < length; i++) {
        const char32_t ch = string->at(static_cast<std::size_t>(i));
        if (ch == 0 || ch > 0xFFFF) {
            need_dict = true;
            break;
        }
        if (ch == 0xFFFE) continue;              /* unmapped character */
        const int l1 = static_cast<int>(ch >> 11), l2 = static_cast<int>(ch >> 7);
        if (level1[l1] == 0xFF) level1[l1] = static_cast<unsigned char>(count2++);
        if (level2[l2] == 0xFF) level2[l2] = static_cast<unsigned char>(count3++);
    }
    if (count2 >= 0xFF || count3 >= 0xFF) need_dict = true;
    if (need_dict) {
        Ref result = dict_new();
        auto* d = static_cast<Dict*>(result.get().object());
        for (int i = 0; i < length; i++) dict_set(d, Obj::small(static_cast<std::int64_t>(string->at(static_cast<std::size_t>(i)))), Obj::small(i));
        return result;
    }
    /* Create a three-level trie */
    std::string map(static_cast<std::size_t>(32 + 16 * count2 + 128 * count3), '\0');
    auto* mlevel1 = reinterpret_cast<unsigned char*>(map.data());
    unsigned char* mlevel2 = mlevel1 + 32;
    unsigned char* mlevel3 = mlevel2 + 16 * count2;
    std::memcpy(mlevel1, level1, 32);
    std::memset(mlevel2, 0xFF, static_cast<std::size_t>(16 * count2));
    const int blocks = count3;
    count3 = 0;
    for (int i = 1; i < length; i++) {
        const char32_t ch = string->at(static_cast<std::size_t>(i));
        if (ch == 0xFFFE) continue;              /* unmapped character */
        const int o1 = static_cast<int>(ch >> 11), o2 = static_cast<int>((ch >> 7) & 0xF);
        const int i2 = 16 * mlevel1[o1] + o2;
        if (mlevel2[i2] == 0xFF) mlevel2[i2] = static_cast<unsigned char>(count3++);
        const int o3 = static_cast<int>(ch & 0x7F);
        const int i3 = 128 * mlevel2[i2] + o3;
        mlevel3[i3] = static_cast<unsigned char>(i);
    }
    Ref bytes = bytes_new(map);
    return tuple_new({bytes.get(), Obj::small(count2), Obj::small(blocks)});
}
// PyMapping_GetOptionalItem as the two codecs read it: a key an exact dict has not, a KeyError and any other LookupError
// are no mapping
Ref charmap_item(Obj mapping, char32_t c, bool& found) {
    const Obj key = Obj::small(static_cast<std::int64_t>(c));
    found = false;
    if (is_exact_dict(mapping)) {
        Obj v = dict_get(static_cast<Dict*>(mapping.object()), key);
        if (v.is_unset()) return Ref{};
        found = true;
        return Ref::share(v);
    }
    try {
        Ref v = getitem(mapping, key);
        found = true;
        return v;
    } catch (PyError& e) {
        if (!exception_matches(e.exc.get(), Obj::of(exception_class("LookupError")))) rethrow(e);
    }
    return Ref{};
}
long charmap_long(Obj item) {                    // PyLong_AsLong of an int: -1 for one a long does not hold, which no range here has
    std::int64_t value = -1;
    return int_fits_i64(item, value) ? static_cast<long>(value) : -1;
}
Ref decode_charmap(std::string_view data, const std::string& errors, Obj mapping) {   // PyUnicode_DecodeCharmap past its Latin-1 default
    FirstError first;
    if (data.empty()) return str_new("");
    const char* reason = "character maps to <undefined>";
    std::u32string out;
    std::size_t s = 0;
    const std::size_t e = data.size();
    if (is_exact_str(mapping)) {                 // charmap_decode_string: its loops, by the table's width and the writer's, read one table alike
        const Str* map = as_str(mapping);
        const std::size_t maplen = map->length;
        while (s < e) {
            const unsigned char ch = u(data[s]);
            const char32_t x = ch < maplen ? map->at(ch) : 0xfffe;   /* invalid value */
            if (x == 0xfffe) {                   /* undefined mapping */
                s = decode_fallback(out, data, s, s + 1, errors, "charmap", reason, &first);
                continue;
            }
            out += x;
            ++s;
        }
        return str_from_codepoints(out);
    }
    while (s < e) {                              // charmap_decode_mapping
        const unsigned char ch = u(data[s]);
        bool found = false;
        Ref item = charmap_item(mapping, ch, found);   /* Get mapping (char ordinal -> integer, Unicode char or None) */
        bool undefined = !found || item.get() == None();
        if (!undefined) {                        /* Apply mapping */
            if (is_int(item.get())) {
                const long value = charmap_long(item.get());
                if (value == 0xFFFE) undefined = true;
                else {
                    if (value < 0 || value > 0x10FFFF) raise_new("TypeError", "character mapping must be in range(0x110000)");
                    out += static_cast<char32_t>(value);
                }
            } else if (const Str* text = as_str(item.get()); text != nullptr) {
                if (text->length == 1) {
                    const char32_t value = text->at(0);
                    if (value == 0xFFFE) undefined = true;
                    else out += value;
                } else {
                    for (std::size_t k = 0; k < text->length; ++k) out += text->at(k);
                }
            } else {                             /* wrong return value */
                raise_new("TypeError", "character mapping must return integer, None or str");
            }
        }
        if (undefined) {                         /* undefined mapping */
            item = Ref{};
            s = decode_fallback(out, data, s, s + 1, errors, "charmap", reason, &first);
            continue;
        }
        ++s;
    }
    return str_from_codepoints(out);
}
struct CharmapTarget {                           // what an encoder looks a character up in: an encoding map's bytes, or any mapping
    Obj mapping;
    const unsigned char* trie = nullptr;
    std::size_t trie_size = 0;
    std::size_t count2 = 0;
};
int encoding_map_lookup(char32_t c, const CharmapTarget& t) {
    const std::size_t l1 = c >> 11, l2 = (c >> 7) & 0xF, l3 = c & 0x7F;
    if (c > 0xFFFF) return -1;
    if (c == 0) return 0;
    std::size_t i = t.trie[l1];                  /* level 1*/
    if (i == 0xFF) return -1;
    std::size_t at = 32 + 16 * i + l2;           /* level 2*/
    if (at >= t.trie_size) return -1;            // never so in a map charmap_build made: the bytes are read within themselves whatever they say
    i = t.trie[at];
    if (i == 0xFF) return -1;
    at = 32 + 16 * t.count2 + 128 * i + l3;      /* level 3 */
    if (at >= t.trie_size) return -1;
    i = t.trie[at];
    if (i == 0) return -1;
    return static_cast<int>(i);
}
/* Lookup the character in the mapping. On success, return PyLong, PyBytes or None (if the character can't be found).
   If the result is PyLong, put its value in replace. */
Ref charmapencode_lookup(char32_t c, Obj mapping, unsigned char* replace) {
    bool found = false;
    Ref x = charmap_item(mapping, c, found);
    if (!found) return none_ref();               /* No mapping found means: mapping is undefined. */
    if (x.get() == None()) return x;
    if (is_int(x.get())) {
        const long value = charmap_long(x.get());
        if (value < 0 || value > 255) raise_new("TypeError", "character mapping must be in range(256)");
        *replace = static_cast<unsigned char>(value);
        return x;
    }
    if (is_kind(x.get(), Kind::Bytes)) return x;
    /* wrong return value */
    raise_new("TypeError", "character mapping must return integer, bytes or None, not " + name_cut(type_of(x.get())->name, 400));
}
/* lookup the character, put the result in the output string: false where the mapping is undefined (no character was written) */
bool charmapencode_output(char32_t c, const CharmapTarget& t, std::string& out) {
    if (t.trie != nullptr) {
        const int res = encoding_map_lookup(c, t);
        if (res == -1) return false;
        out += static_cast<char>(res);
        return true;
    }
    unsigned char replace = 0;
    Ref rep = charmapencode_lookup(c, t.mapping, &replace);
    if (rep.get() == None()) return false;
    if (is_int(rep.get())) out += static_cast<char>(replace);
    else out += bytes_data(rep.get());
    return true;
}
/* handle an error in _PyUnicode_EncodeCharmap() */
void charmap_encoding_error(const Str* s, Obj text, std::size_t& inpos, const CharmapTarget& t, const std::string& errors, std::string& out,
                            FirstError& first) {
    const char* encoding = "charmap";
    const char* reason = "character maps to <undefined>";
    const std::size_t size = s->length;
    const std::size_t collstartpos = inpos;      /* startpos for collecting unencodable chars */
    std::size_t collendpos = inpos + 1;
    while (collendpos < size) {                  /* find all unencodable characters */
        const char32_t ch = s->at(collendpos);
        if (t.trie != nullptr) {
            if (encoding_map_lookup(ch, t) != -1) break;
            ++collendpos;
            continue;
        }
        unsigned char replace = 0;
        Ref rep = charmapencode_lookup(ch, t.mapping, &replace);
        if (rep.get() != None()) break;
        ++collendpos;
    }
    auto through = [&](char32_t c) {             // a replacement's character through the mapping: one it has not is the whole error
        if (!charmapencode_output(c, t, out)) raise_encode_error(encoding, text, collstartpos, collendpos, reason, &first);
    };
    if (errors == "strict") raise_encode_error(encoding, text, collstartpos, collendpos, reason);
    if (errors == "replace") {
        for (std::size_t collpos = collstartpos; collpos < collendpos; ++collpos) through(U'?');
    } else if (errors == "ignore") {
    } else if (errors == "xmlcharrefreplace") {  /* generate replacement */
        for (std::size_t collpos = collstartpos; collpos < collendpos; ++collpos)
            for (char c : "&#" + std::to_string(static_cast<int>(s->at(collpos))) + ";") through(u(c));
    } else if (errors == "backslashreplace" || errors == "namereplace") {   // the registry's handler gives a str, which goes through the mapping
        first.note(collstartpos, collendpos, reason);    // unicode_encode_call_errorhandler: the exception is made before the handler runs
        std::string rep;
        encode_fallback(rep, s, collstartpos, collendpos, errors);
        for (char c : rep) through(u(c));
    } else if (errors == "surrogateescape") {    // PyCodec_SurrogateEscapeErrors gives bytes, which are the output as they are
        first.note(collstartpos, collendpos, reason);
        std::string rep;
        for (std::size_t k = collstartpos; k < collendpos; ++k) {
            const char32_t ch = s->at(k);
            if (ch < 0xdc80 || ch > 0xdcff) raise_encode_error(encoding, text, collstartpos, collendpos, reason, &first);   /* Not a UTF-8b surrogate */
            rep += static_cast<char>(ch - 0xdc00);
        }
        out += rep;
    } else {                                     // PyCodec_SurrogatePassErrors knows no encoding of this name: the error itself
        if (errors != "surrogatepass") unknown_handler(errors);
        raise_encode_error(encoding, text, collstartpos, collendpos, reason, &first);
    }
    inpos = collendpos;
}
std::string encode_charmap(const Str* s, Obj text, const std::string& errors, const CharmapTarget& t) {   // _PyUnicode_EncodeCharmap past its Latin-1 default
    FirstError first;
    std::string out;
    const std::size_t size = s->length;
    std::size_t inpos = 0;                       /* current input position */
    while (inpos < size) {
        const char32_t ch = s->at(inpos);
        /* try to encode it */
        if (!charmapencode_output(ch, t, out)) charmap_encoding_error(s, text, inpos, t, errors, out, first);   /* unencodable character */
        else ++inpos;                            /* done with this character => adjust input position */
    }
    return out;
}
// UTF-7 (C-7-111; RFC 2152), from Objects/unicodeobject.c: PyUnicode_DecodeUTF7Stateful and _PyUnicode_EncodeUTF7. "We encode
// conservatively and decode liberally."
namespace utf7 {
bool is_base64(std::uint32_t c) {                /* Is c a base-64 character? */
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '+' || c == '/';
}
std::uint32_t from_base64(std::uint32_t c) {     /* given that c is a base-64 character, what is its base-64 value? */
    return (c >= 'A' && c <= 'Z') ? c - 'A' : (c >= 'a' && c <= 'z') ? c - 'a' + 26 : (c >= '0' && c <= '9') ? c - '0' + 52 : c == '+' ? 62 : 63;
}
char to_base64(unsigned long n) {                /* What is the base-64 character of the bottom 6 bits of n? */
    return "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"[n & 0x3f];
}
/* DECODE_DIRECT: this byte encountered in a UTF-7 string should be decoded as itself.  We are permissive on decoding; the only
 * ASCII byte not decoding to itself is the + which begins a base64 string. */
bool decode_direct(std::uint32_t c) { return c <= 127 && c != '+'; }
/* The UTF-7 encoder treats ASCII characters differently according to whether they are Set D, Set O, Whitespace, or special
 * (i.e. none of the above).  See RFC2152.  This array identifies these different sets:
 * 0 : "Set D"  alphanumeric and '(),-./:?
 * 1 : "Set O"  !"#$%&*;<=>@[]^_`{|}
 * 2 : "whitespace"  ht nl cr sp
 * 3 : special (must be base64 encoded)  everything else (i.e. +\~ and non-printing codes 0-8 11-12 14-31 127) */
const char category[128] = {
/* nul soh stx etx eot enq ack bel bs  ht  nl  vt  np  cr  so  si  */
    3,  3,  3,  3,  3,  3,  3,  3,  3,  2,  2,  3,  3,  2,  3,  3,
/* dle dc1 dc2 dc3 dc4 nak syn etb can em  sub esc fs  gs  rs  us  */
    3,  3,  3,  3,  3,  3,  3,  3,  3,  3,  3,  3,  3,  3,  3,  3,
/* sp   !   "   #   $   %   &   '   (   )   *   +   ,   -   .   /  */
    2,  1,  1,  1,  1,  1,  1,  0,  0,  0,  1,  3,  0,  0,  0,  0,
/*  0   1   2   3   4   5   6   7   8   9   :   ;   <   =   >   ?  */
    0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  1,  1,  1,  1,  0,
/*  @   A   B   C   D   E   F   G   H   I   J   K   L   M   N   O  */
    1,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,
/*  P   Q   R   S   T   U   V   W   X   Y   Z   [   \   ]   ^   _  */
    0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  1,  3,  1,  1,  1,
/*  `   a   b   c   d   e   f   g   h   i   j   k   l   m   n   o  */
    1,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,
/*  p   q   r   s   t   u   v   w   x   y   z   {   |   }   ~  del */
    0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  1,  1,  1,  3,  3,
};
/* ENCODE_DIRECT: this character should be encoded as itself. */
bool encode_direct(std::uint32_t c) { return c < 128 && c > 0 && category[c] != 3; }
}  // namespace utf7
/* The decoder.  The only state we preserve is our read position, i.e. how many characters we have consumed.  So if we end in
 * the middle of a shift sequence we have to back off the read position and the output to the beginning of the sequence,
 * otherwise we lose all the shift state (seen bits, number of bits seen, high surrogate). */
Ref decode_utf7(std::string_view data, const std::string& errors, std::size_t* consumed) {
    FirstError first;
    using namespace utf7;
    const std::size_t size = data.size();
    if (size == 0) {
        if (consumed != nullptr) *consumed = 0;
        return str_new("");
    }
    std::u32string out;
    std::size_t startinpos = 0;                  // set at each '+', which every use of it follows
    bool inShift = false;
    std::size_t shiftOutStart = 0;
    unsigned int base64bits = 0;
    unsigned long base64buffer = 0;
    std::uint32_t surrogate = 0;
    std::size_t s = 0;
    const std::size_t e = size;
    while (true) {
        while (s < e) {
            const char* errmsg = nullptr;
            const std::uint32_t ch = u(data[s]);
            if (inShift) {                       /* in a base-64 section */
                if (is_base64(ch)) {             /* consume a base-64 character */
                    base64buffer = (base64buffer << 6) | from_base64(ch);
                    base64bits += 6;
                    s++;
                    if (base64bits >= 16) {      /* we have enough bits for a UTF-16 value */
                        const std::uint32_t outCh = static_cast<std::uint32_t>(base64buffer >> (base64bits - 16));
                        base64bits -= 16;
                        base64buffer &= (1UL << base64bits) - 1;   /* clear high bits */
                        if (surrogate) {         /* expecting a second surrogate */
                            if (outCh >= 0xDC00 && outCh <= 0xDFFF) {
                                out += static_cast<char32_t>(0x10000 + (((surrogate & 0x03FF) << 10) | (outCh & 0x03FF)));
                                surrogate = 0;
                                continue;
                            }
                            out += static_cast<char32_t>(surrogate);
                            surrogate = 0;
                        }
                        if (outCh >= 0xD800 && outCh <= 0xDBFF) surrogate = outCh;   /* first surrogate */
                        else out += static_cast<char32_t>(outCh);
                    }
                } else {                         /* now leaving a base-64 section */
                    inShift = false;
                    if (base64bits > 0) {        /* left-over bits */
                        if (base64bits >= 6) {   /* We've seen at least one base-64 character */
                            s++;
                            errmsg = "partial character in shift sequence";
                        } else if (base64buffer != 0) {   /* Some bits remain; they should be zero */
                            s++;
                            errmsg = "non-zero padding bits in shift sequence";
                        }
                    }
                    if (errmsg == nullptr) {
                        if (surrogate && decode_direct(ch)) out += static_cast<char32_t>(surrogate);
                        surrogate = 0;
                        if (ch == '-') s++;      /* '-' is absorbed; other terminating characters are preserved */
                    }
                }
            } else if (ch == '+') {
                startinpos = s;
                s++;                             /* consume '+' */
                if (s < e && data[s] == '-') {   /* '+-' encodes '+' */
                    s++;
                    out += U'+';
                } else if (s < e && !is_base64(u(data[s]))) {
                    s++;
                    errmsg = "ill-formed sequence";
                } else {                         /* begin base64-encoded section */
                    inShift = true;
                    surrogate = 0;
                    shiftOutStart = out.size();
                    base64bits = 0;
                    base64buffer = 0;
                }
            } else if (decode_direct(ch)) {      /* character decodes as itself */
                s++;
                out += static_cast<char32_t>(ch);
            } else {
                startinpos = s;
                s++;
                errmsg = "unexpected special character";
            }
            if (errmsg != nullptr) s = decode_fallback(out, data, startinpos, s, errors, "utf7", errmsg, &first);   // utf7Error
        }
        /* end of string */
        if (inShift && consumed == nullptr) {    /* in shift sequence, no more to follow */
            inShift = false;                     /* if we're in an inconsistent state, that's an error */
            if (surrogate || base64bits >= 6 || (base64bits > 0 && base64buffer != 0)) {
                s = decode_fallback(out, data, startinpos, size, errors, "utf7", "unterminated shift sequence", &first);
                if (s < e) continue;             // restart
            }
        }
        break;
    }
    if (consumed != nullptr) {                   /* return state */
        if (inShift) {
            *consumed = startinpos;
            out.resize(shiftOutStart);           /* back off output */
        } else {
            *consumed = s;
        }
    }
    return str_from_codepoints(out);
}
std::string encode_utf7(const Str* text) {
    using namespace utf7;
    std::string out;
    bool inShift = false;
    unsigned int base64bits = 0;
    unsigned long base64buffer = 0;
    for (std::size_t i = 0, len = text->length; i < len; ++i) {
        std::uint32_t ch = text->at(i);
        if (inShift) {
            if (encode_direct(ch)) {             /* shifting out */
                if (base64bits) {                /* output remaining bits */
                    out += to_base64(base64buffer << (6 - base64bits));
                    base64buffer = 0;
                    base64bits = 0;
                }
                inShift = false;
                /* Characters not in the BASE64 set implicitly unshift the sequence so no '-' is required, except if the
                   character is itself a '-' */
                if (is_base64(ch) || ch == '-') out += '-';
                out += static_cast<char>(ch);
                continue;
            }
        } else {                                 /* not in a shift sequence */
            if (ch == '+') {
                out += "+-";
                continue;
            }
            if (encode_direct(ch)) {
                out += static_cast<char>(ch);
                continue;
            }
            out += '+';
            inShift = true;
        }
        if (ch >= 0x10000) {                     // encode_char: /* code first surrogate */
            base64bits += 16;
            base64buffer = (base64buffer << 16) | (0xD800 - (0x10000 >> 10) + (ch >> 10));
            while (base64bits >= 6) {
                out += to_base64(base64buffer >> (base64bits - 6));
                base64bits -= 6;
            }
            ch = 0xDC00 + (ch & 0x3FF);          /* prepare second surrogate */
        }
        base64bits += 16;
        base64buffer = (base64buffer << 16) | ch;
        while (base64bits >= 6) {
            out += to_base64(base64buffer >> (base64bits - 6));
            base64bits -= 6;
        }
    }
    if (base64bits) out += to_base64(base64buffer << (6 - base64bits));
    if (inShift) out += '-';
    return out;
}
// the registry's hook with (value, encoding, errors or None): errors is a C string CPython leaves NULL when it was not given
Ref registry_call(const Ref& hook, Obj value, const std::string& encoding, const std::string* errors) {
    ensure_codecs();
    Ref enc = str_new(encoding);
    Ref err = errors == nullptr ? none_ref() : str_new(*errors);
    return invoke(hook.get(), {value, enc.get(), err.get()});
}
Ref decode_with(std::string_view s, const std::string* encoding, const std::string* errors) {   // PyUnicode_Decode
    if (s.empty()) return str_new("");
    const std::string e = errors == nullptr ? "strict" : *errors;
    if (encoding == nullptr) return decode_utf8(s, e);
    switch (fast_codec(*encoding)) {
        case Codec::Utf8: return decode_utf8(s, e);
        case Codec::Ascii: return decode_ascii(s, e);
        case Codec::Latin1: return decode_latin1(s);
        case Codec::Utf16: return decode_utf16(s, e, nullptr, nullptr);
        case Codec::Utf32: return decode_utf32(s, e, nullptr, nullptr);
        case Codec::Registry: break;
    }
    Ref data = bytes_new(s);
    return registry_call(codec_hooks().text_decode, data.get(), *encoding, errors);
}
Ref encode_with(Obj text, const std::string* encoding, const std::string* errors) {   // PyUnicode_AsEncodedString
    const Str* s = as_str(text);
    const std::string e = errors == nullptr ? "strict" : *errors;
    if (encoding == nullptr) return bytes_new(encode_utf8(s, text, e));
    switch (fast_codec(*encoding)) {
        case Codec::Utf8: return bytes_new(encode_utf8(s, text, e));
        case Codec::Ascii: return bytes_new(encode_ucs1(s, text, 128, e));
        case Codec::Latin1: return bytes_new(encode_ucs1(s, text, 256, e));
        case Codec::Utf16: return bytes_new(encode_utf_wide(s, text, e, 0, 2));
        case Codec::Utf32: return bytes_new(encode_utf_wide(s, text, e, 0, 4));
        case Codec::Registry: break;
    }
    return registry_call(codec_hooks().text_encode, text, *encoding, errors);
}
// The clinic's str converter for a C string (PyUnicode_AsUTF8AndSize, then the string's length against strlen): a lone
// surrogate is the UTF-8 codec's own error, raised before an embedded null is looked for and whatever the call would have
// done with the name (review A92, RL-1323). Only a str of wide characters can hold one
const std::string& c_string(Obj v) {
    const Str* s = as_str(v);
    if (s->width > 1) (void)encode_utf8(s, v, "strict");
    no_null(s->text);
    return s->text;
}
std::string text_argument(Obj v, const std::string& function, const char* name) {
    if (as_str(v) == nullptr) raise_new("TypeError", function + "() argument '" + name + "' must be str, not " + bad_argument_type(v));
    return c_string(v);
}
// _PyArg_UnpackKeywords for N optional parameters given by position or by name: the call is bound, with the parser's errors
// in its order, before any value is converted (review A92, RL-1322). Without keywords the values are where they stand
template <std::size_t N>
std::array<Obj, N> bound(Args a, const char* function, std::initializer_list<const char*> names) {
    std::array<Obj, N> out{};
    if (a.nkw == 0 && a.npos <= N) {
        for (std::size_t i = 0; i < a.npos; ++i) out[i] = a.pos(i);
        return out;
    }
    Ref got = clinic_unpack(function, names, 0, 0, static_cast<int>(N), a);
    const auto& items = static_cast<List*>(got.get().object())->items;
    for (std::size_t i = 0; i < N; ++i) out[i] = items[i] == absent() ? Obj{} : items[i];
    return out;                                  // the call's own references keep the values
}
// (encoding='utf-8', errors='strict'), by position or by name; one not given stays unset, as the C string stays NULL
void codec_args(Args a, const std::string& function, std::optional<std::string>& encoding, std::optional<std::string>& errors) {
    const std::array<Obj, 2> given = bound<2>(a, function.c_str(), {"encoding", "errors"});
    if (!given[0].is_unset()) encoding = text_argument(given[0], function, "encoding");
    if (!given[1].is_unset()) errors = text_argument(given[1], function, "errors");
}
Ref decode_m(Obj self, Args a) {
    std::optional<std::string> encoding, errors;
    codec_args(a, "decode", encoding, errors);
    std::string copy = bytes_data(self);
    return decode_with(copy, encoding ? &*encoding : nullptr, errors ? &*errors : nullptr);
}
Ref str_encode_m(Obj self, Args a) {
    std::optional<std::string> encoding, errors;
    codec_args(a, "encode", encoding, errors);
    return encode_with(self, encoding ? &*encoding : nullptr, errors ? &*errors : nullptr);
}

// ---- construction ----
struct SourceArgs { Obj source, encoding, errors; };
SourceArgs source_args(Args a, const char* function) {
    const std::array<Obj, 3> given = bound<3>(a, function, {"source", "encoding", "errors"});
    SourceArgs out{given[0], given[1], given[2]};
    if (!out.encoding.is_unset()) text_argument(out.encoding, function, "encoding");
    if (!out.errors.is_unset()) text_argument(out.errors, function, "errors");
    return out;
}
std::string encoded_source(const SourceArgs& s) {
    std::optional<std::string> encoding, errors;
    if (!s.encoding.is_unset()) encoding = name_arg(s.encoding)->text;
    if (!s.errors.is_unset()) errors = name_arg(s.errors)->text;
    Ref made = encode_with(s.source, encoding ? &*encoding : nullptr, errors ? &*errors : nullptr);
    return bytes_data(made.get());
}
// `of_str`: the words for an item that is no integer when the source is a str (bytearray.extend's)
std::string from_iterator(Obj it, const char* range_message, std::int64_t hint = -1, const char* of_str = nullptr) {
    std::string out;
    if (hint > 0) {                                  // the writer's first size is the hint: MemoryError at once where no host has it (RL-1304)
        try {
            out.reserve(static_cast<std::size_t>(hint));
        } catch (const std::bad_alloc&) {
            raise_no_memory();
        } catch (const std::length_error&) {
            raise_no_memory();
        }
    }
    for (Ref v = for_next(it); !is_end(v); v = next_after(v, it)) {
        if (of_str == nullptr) {
            out += static_cast<char>(byte_value(v.get(), range_message));
            continue;
        }
        try {                                        // bytearray_extend_impl: _getbytevalue's TypeError, not PyIter_Next's (RL-1317)
            out += static_cast<char>(byte_value(v.get(), range_message));
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
            raise_new("TypeError", of_str);
        }
    }
    return out;
}
Ref bytes_new_exact(Args rest);
Ref bytes_new_m(Obj self, Args a) {               // bytes_new_impl, and bytes_subtype_new for a subclass: the octets copied into its instance
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    Ref made = bytes_new_exact(Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
    if (cls == types().bytes) return made;
    return own(new BytesInstance(cls, Kind::Bytes, bytes_data(made.get())));
}
Ref bytes_new_exact(Args rest) {
    SourceArgs s = source_args(rest, "bytes");
    if (s.source.is_unset()) {
        if (!s.encoding.is_unset()) raise_new("TypeError", "encoding without a string argument");
        if (!s.errors.is_unset()) raise_new("TypeError", "errors without a string argument");
        return bytes_new("");
    }
    Obj x = s.source;
    if (!s.encoding.is_unset()) {
        if (as_str(x) == nullptr) raise_new("TypeError", "encoding without a string argument");
        return bytes_new(encoded_source(s));
    }
    if (!s.errors.is_unset())
        raise_new("TypeError", as_str(x) != nullptr ? "string argument without an encoding" : "errors without a string argument");
    if (Obj special = type_lookup(type_of(x), BELLA_NAME("__bytes__")); !special.is_unset()) {
        bool found = false;
        Ref r = call_special(x, "__bytes__", {}, &found);
        if (!is_kind(r.get(), Kind::Bytes))
            raise_new("TypeError", fully_qualified_name(type_of(x)) + ".__bytes__() must return a bytes, not " + fully_qualified_name(type_of(r.get())));
        return r;
    }
    if (as_str(x) != nullptr) raise_new("TypeError", "string argument without an encoding");
    if (has_index(x)) {
        std::int64_t size = 0;
        bool is_count = true;
        try {
            size = index_value(x);
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
            is_count = false;
        }
        if (is_count) {
            if (size < 0) raise_new("ValueError", "negative count");
            return bytes_new(std::string(static_cast<std::size_t>(size), '\0'));
        }
    }
    if (exact_bytes(x)) return Ref::share(x);   // PyBytes_FromObject: an exact bytes is itself; a subclass's octets are copied
    if (is_bytes_like(x)) return bytes_new(bytes_data(x));
    if (is_memoryview(x)) return bytes_new(view_copy(x));   // _PyBytes_FromBuffer: PyBUF_FULL_RO, then a contiguous copy
    if (!type_lookup(type_of(x), BELLA_NAME("__buffer__")).is_unset()) throw NotImplemented("[P2+] the buffer protocol (__buffer__)");
    Ref it;
    try {
        it = iter(x);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        raise_new("TypeError", "cannot convert '" + name_cut(type_of(x)->name, 200) + "' object to bytes");
    }
    return bytes_from_iterator(it.get(), x);     // the iterator first, then the hint
}
Ref bytearray_new_m(Obj self, Args a) {           // tp_new: an empty one; __init__ fills it (a subclass's: its storage beside the octets)
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    if (cls != types().bytearray) return own(new BytesInstance(cls, Kind::ByteArray, ""));
    return new_bytearray("");
}
void not_exported(Obj self) {                     // _canresize
    if (static_cast<BytesObject*>(self.object())->exports > 0) raise_new("BufferError", "Existing exports of data: object cannot be re-sized");
}
void can_resize(Obj self, std::size_t size) {     // as PyByteArray_Resize asks it: the same size is no change
    if (static_cast<BytesObject*>(self.object())->data.size() != size) not_exported(self);
}
Ref bytearray_init_m(Obj self, Args a) {          // bytearray___init___impl
    SourceArgs s = source_args(a, "bytearray");
    not_exported(self);                          // any export refuses the call, whatever the source and the size
    std::string& out = bytes_data(self);
    out.clear();                                 // "Empty any previous contents (do this first of all!)": what the source's
                                                 // code sees, and what a failure leaves (review A91, RL-1313)
    if ((!s.encoding.is_unset() || !s.errors.is_unset()) && s.source.is_unset())
        raise_new("TypeError", !s.encoding.is_unset() ? "encoding without a string argument" : "errors without a string argument");
    if (s.source.is_unset()) return none_ref();
    Obj x = s.source;
    if (as_str(x) != nullptr) {
        if (s.encoding.is_unset()) raise_new("TypeError", "string argument without an encoding");
        out = encoded_source(s);
        return none_ref();
    }
    if (!s.encoding.is_unset() || !s.errors.is_unset())
        raise_new("TypeError", !s.encoding.is_unset() ? "encoding without a string argument" : "errors without a string argument");
    if (has_index(x)) {
        std::int64_t size = 0;
        bool is_count = true;
        try {
            size = index_value(x);
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
            is_count = false;
        }
        if (is_count) {
            if (size < 0) raise_new("ValueError", "negative count");
            can_resize(self, static_cast<std::size_t>(size));
            out.assign(static_cast<std::size_t>(size), '\0');
            return none_ref();
        }
    }
    if (is_bytes_like(x)) {                      // the buffer as it is now: the object itself has just been emptied
        std::string copy = bytes_data(x);
        can_resize(self, copy.size());
        out = std::move(copy);
        return none_ref();
    }
    if (is_memoryview(x)) {                      // PyObject_GetBuffer(PyBUF_FULL_RO) and PyBuffer_ToContiguous
        std::string copy = view_copy(x);
        can_resize(self, copy.size());
        out = std::move(copy);
        return none_ref();
    }
    if (!type_lookup(type_of(x), BELLA_NAME("__buffer__")).is_unset()) throw NotImplemented("[P2+] the buffer protocol (__buffer__)");
    // An exact list or tuple of exact ints is written in one piece, and a value out of range leaves the bytearray empty;
    // with any other item it is read as every iterable is
    if ((is_kind(x, Kind::List) || is_kind(x, Kind::Tuple)) && !is_subclass_instance(x)) {
        const std::vector<Obj>& items = is_kind(x, Kind::List) ? static_cast<List*>(x.object())->items : static_cast<Tuple*>(x.object())->items;
        bool exact = true;
        std::string made;
        for (Obj item : items) {
            if (!item.is_small() && !(is_kind(item, Kind::BigInt) && !is_subclass_instance(item))) {   // PyLong_CheckExact
                exact = false;
                break;
            }
            made += static_cast<char>(byte_value(item, "byte must be in range(0, 256)"));
        }
        if (exact) {
            can_resize(self, made.size());
            out = std::move(made);
            return none_ref();
        }
    }
    Ref it;
    try {
        it = iter(x);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        raise_new("TypeError", "cannot convert '" + name_cut(type_of(x)->name, 200) + "' object to bytearray");
    }
    // each byte is appended as it comes: what the iterator's code sees of the bytearray, and what stays when it raises.
    // An export taken meanwhile refuses the next byte (PyByteArray_Resize)
    for (Ref v = for_next(it.get()); !is_end(v); v = next_after(v, it.get())) {
        const char byte = static_cast<char>(byte_value(v.get(), "byte must be in range(0, 256)"));
        not_exported(self);
        bytes_data(self).push_back(byte);
    }
    return none_ref();
}

// ---- a bytearray changes ----
bool is_slice(Obj v) { return is_kind(v, Kind::Slice); }
// the index's __index__ first, then the length as that left it (RL-1169)
std::size_t byte_index(Obj key, const std::string& s, const char* range_message, const char* type_message) {
    if (!has_index(key)) raise_new("TypeError", std::string(type_message) + " indices must be integers or slices, not " + name_cut(type_of(key)->name, 200));
    std::int64_t i = index_value(key, "IndexError");
    if (i < 0) i += static_cast<std::int64_t>(s.size());
    if (i < 0 || i >= static_cast<std::int64_t>(s.size())) raise_new("IndexError", range_message);
    return static_cast<std::size_t>(i);
}
// bytearray_setslice_linear: [lo, hi) becomes `values`; a change of size asks _canresize
void setslice_linear(Obj self, std::int64_t lo, std::int64_t hi, std::string_view values) {
    std::string& s = bytes_data(self);
    can_resize(self, s.size() - static_cast<std::size_t>(hi - lo) + values.size());
    s.replace(static_cast<std::size_t>(lo), static_cast<std::size_t>(hi - lo), values);
}
// bytearray_ass_subscript_lock_held: `values` Unset deletes. An index (its __index__, then the value's, then the length:
// GH-91153); a slice unpacked and fitted to the length; a value that is not a bytearray, or is this one, made one by
// PyByteArray_FromObject and the whole done again with it, so a slice's bounds are read twice (RL-1169, RL-1170)
void bytearray_assign(Obj self, Obj index, Obj values) {
    std::int64_t start, stop, step, slicelen;
    if (!is_slice(index)) {
        if (!has_index(index)) raise_new("TypeError", "bytearray indices must be integers or slices, not " + name_cut(type_of(index)->name, 200));
        std::int64_t i = index_value(index, "IndexError");
        int ival = values.is_unset() ? -1 : byte_value(values);
        std::string& s = bytes_data(self);
        if (i < 0) i += static_cast<std::int64_t>(s.size());
        if (i < 0 || i >= static_cast<std::int64_t>(s.size())) raise_new("IndexError", "bytearray index out of range");
        if (!values.is_unset()) {
            s[static_cast<std::size_t>(i)] = static_cast<char>(ival);
            return;
        }
        start = i;
        stop = i + 1;
        step = 1;
        slicelen = 1;
    } else {
        SliceBounds unpacked = slice_unpack(index);
        auto adjusted = slice_adjust(unpacked, static_cast<std::int64_t>(bytes_data(self).size()));
        start = adjusted[0];
        stop = adjusted[1];
        step = adjusted[2];
        slicelen = adjusted[3];
    }
    std::string given;
    if (!values.is_unset()) {
        if (values == self || !is_bytearray(values)) {
            ClassObject* vt = type_of(values);
            if (has_index(values) || as_str(values) != nullptr || is_complex(values) || !type_lookup(vt, BELLA_NAME("__int__")).is_unset() ||
                !type_lookup(vt, BELLA_NAME("__float__")).is_unset())   // PyNumber_Check, PyUnicode_Check
                raise_new("TypeError", "can assign only bytes, buffers, or iterables of ints in range(0, 256)");
            Ref copy = invoke(Obj::of(types().bytearray), {values});   // PyByteArray_FromObject
            bytearray_assign(self, index, copy.get());
            return;
        }
        given = bytes_data(values);
    }
    if ((step < 0 && start < stop) || (step > 0 && start > stop)) stop = start;   // b[5:2] = ... inserts before 5
    if (step == 1) {
        setslice_linear(self, start, stop, given);
        return;
    }
    std::string& s = bytes_data(self);
    if (given.empty()) {                         // an extended slice deleted (an empty value too, as the C has it)
        not_exported(self);                      // _canresize, before the count is looked at
        if (slicelen == 0) return;
        if (step < 0) {
            start = start + step * (slicelen - 1);
            step = -step;
        }
        std::string out;
        std::int64_t next = start, left = slicelen;
        for (std::int64_t i = 0; i < static_cast<std::int64_t>(s.size()); ++i) {
            if (left > 0 && i == next) { next += step; --left; continue; }
            out += s[static_cast<std::size_t>(i)];
        }
        s = std::move(out);
        return;
    }
    if (static_cast<std::int64_t>(given.size()) != slicelen)
        raise_new("ValueError", "attempt to assign bytes of size " + std::to_string(given.size()) + " to extended slice of size " + std::to_string(slicelen));
    for (std::int64_t k = 0, at = start; k < slicelen; ++k, at += step) s[static_cast<std::size_t>(at)] = given[static_cast<std::size_t>(k)];
}
Ref setitem_m(Obj self, Args a) {
    dunder_args(self, a, "__setitem__", 2);
    bytearray_assign(self, a.pos(0), a.pos(1));
    return none_ref();
}
Ref delitem_m(Obj self, Args a) {
    dunder_args(self, a, "__delitem__", 1);
    bytearray_assign(self, a.pos(0), Obj{});
    return none_ref();
}
Ref append_m(Obj self, Args a) {
    onearg(a, "bytearray.append");
    int v = byte_value(a.pos(0));
    can_resize(self, bytes_data(self).size() + 1);
    bytes_data(self) += static_cast<char>(v);
    return none_ref();
}
Ref extend_m(Obj self, Args a) {
    onearg(a, "bytearray.extend");
    Obj x = a.pos(0);
    if (is_bytes_like(x)) {
        std::string copy = bytes_data(x);
        can_resize(self, bytes_data(self).size() + copy.size());
        bytes_data(self) += copy;
        return none_ref();
    }
    if (is_memoryview(x)) {                      // bytearray_extend: a buffer is bytearray_setslice at the end (RL-894)
        if (!view_simple_ok(x)) raise_new("TypeError", "can't set bytearray slice from memoryview");
        std::string copy(simple_view(x));
        can_resize(self, bytes_data(self).size() + copy.size());
        bytes_data(self) += copy;
        return none_ref();
    }
    if (!type_lookup(type_of(x), BELLA_NAME("__buffer__")).is_unset()) throw NotImplemented("[P2+] the buffer protocol (__buffer__)");
    Ref it;
    try {
        it = iter(x);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        raise_new("TypeError", "can't extend bytearray with " + tp_name_100(x));
    }
    const std::int64_t hint = length_hint(x);        // bytearray_extend_impl: the iterator first, then the hint, which sizes the buffer
    std::string more = from_iterator(it.get(), "byte must be in range(0, 256)", hint,
                                     as_str(x) != nullptr ? "expected iterable of integers; got: 'str'" : nullptr);
    it = Ref{};                                  // the iterator is let go before the bytes are put in (RL-1316)
    can_resize(self, bytes_data(self).size() + more.size());
    bytes_data(self) += more;
    return none_ref();
}
Ref insert_m(Obj self, Args a) {
    clinic(a, "insert", "bytearray.insert", 2, 2);
    std::int64_t i = ssize_arg(a.pos(0));
    int v = byte_value(a.pos(1));
    std::string& s = bytes_data(self);
    auto n = static_cast<std::int64_t>(s.size());
    if (i < 0) { i += n; if (i < 0) i = 0; }
    if (i > n) i = n;
    can_resize(self, s.size() + 1);
    s.insert(static_cast<std::size_t>(i), 1, static_cast<char>(v));
    return none_ref();
}
Ref common_reduce(Obj self, std::int64_t proto) {   // _common_reduce: the class, the octets as the protocol takes them, the state
    Ref getstate = getattr(self, BELLA_NAME("__getstate__"));   // _PyObject_GetState
    Ref state = invoke(getstate.get(), {});
    const std::string& s = bytes_data(self);
    Ref args;
    if (s.empty()) {
        args = tuple_new({});
    } else if (proto < 3) {                      // a str by latin-1, for Python 2's sake
        std::u32string text;
        for (char c : s) text += static_cast<char32_t>(static_cast<unsigned char>(c));
        Ref latin1 = str_from_codepoints(text), codec = str_new("latin-1");
        args = tuple_new({latin1.get(), codec.get()});
    } else {
        Ref octets = bytes_new(s);
        args = tuple_new({octets.get()});
    }
    return tuple_new({Obj::of(type_of(self)), args.get(), state.get()});
}
Ref reduce_m(Obj self, Args a) {                 // bytearray.__reduce__
    noargs(a, "bytearray.__reduce__");
    return common_reduce(self, 2);
}
Ref reduce_ex_m(Obj self, Args a) {              // bytearray.__reduce_ex__(proto=0, /)
    clinic(a, "__reduce_ex__", "bytearray.__reduce_ex__", 0, 1);
    return common_reduce(self, a.npos == 1 ? c_int_arg(a.pos(0)) : 0);
}
Ref pop_m(Obj self, Args a) {
    clinic(a, "pop", "bytearray.pop", 0, 1);
    std::int64_t i = a.npos == 1 ? ssize_arg(a.pos(0)) : -1;
    std::string& s = bytes_data(self);
    if (s.empty()) raise_new("IndexError", "pop from empty bytearray");
    auto n = static_cast<std::int64_t>(s.size());
    if (i < 0) i += n;
    if (i < 0 || i >= n) raise_new("IndexError", "pop index out of range");
    int v = u(s[static_cast<std::size_t>(i)]);
    can_resize(self, s.size() - 1);
    s.erase(static_cast<std::size_t>(i), 1);
    return small(v);
}
Ref remove_m(Obj self, Args a) {
    onearg(a, "bytearray.remove");
    int v = byte_value(a.pos(0));
    std::string& s = bytes_data(self);
    std::size_t at = s.find(static_cast<char>(v));
    if (at == std::string::npos) raise_new("ValueError", "value not found in bytearray");
    can_resize(self, s.size() - 1);
    s.erase(at, 1);
    return none_ref();
}
Ref reverse_m(Obj self, Args a) {
    noargs(a, "bytearray.reverse");
    std::reverse(bytes_data(self).begin(), bytes_data(self).end());
    return none_ref();
}
Ref clear_m(Obj self, Args a) {
    noargs(a, "bytearray.clear");
    can_resize(self, 0);
    bytes_data(self).clear();
    return none_ref();
}
Ref copy_m(Obj self, Args a) {
    noargs(a, "bytearray.copy");
    return new_bytearray(bytes_data(self));
}
Ref resize_m(Obj self, Args a) {
    onearg(a, "bytearray.resize");
    std::int64_t size = ssize_arg(a.pos(0));
    if (size < 0) raise_new("ValueError", "Can only resize to positive sizes, got " + std::to_string(size));
    can_resize(self, static_cast<std::size_t>(size));
    bytes_data(self).resize(static_cast<std::size_t>(size), '\0');
    return none_ref();
}
Ref take_bytes_m(Obj self, Args a) {              // bytearray.take_bytes(n=None): the first n, removed
    clinic(a, "take_bytes", "bytearray.take_bytes", 0, 1);
    std::string& s = bytes_data(self);
    auto size = static_cast<std::int64_t>(s.size());
    if (a.npos == 1 && a.pos(0) != None() && !has_index(a.pos(0))) raise_new("TypeError", "n must be an integer or None");
    std::int64_t n = a.npos == 0 || a.pos(0) == None() ? size : index_value(a.pos(0));
    if (n < 0) n += size;
    if (n < 0 || n > size) raise_new("IndexError", "can't take " + std::to_string(n) + " bytes outside size " + std::to_string(size));
    not_exported(self);                          // asked outright, whatever n is
    Ref out = bytes_new(std::string_view(s).substr(0, static_cast<std::size_t>(n)));
    s.erase(0, static_cast<std::size_t>(n));
    return out;
}
Ref iadd_m(Obj self, Args a) {
    dunder_args(self, a, "__iadd__", 1);
    bytes_iadd(self, a.pos(0));
    return Ref::share(self);
}
Ref imul_m(Obj self, Args a) {
    dunder_args(self, a, "__imul__", 1);
    return bytes_repeat(self, index_value(a.pos(0)), true);
}
Ref bytes_dunder_m(Obj self, Args a) {
    noargs(a, "bytes.__bytes__");
    return exact_bytes(self) ? Ref::share(self) : bytes_new(bytes_data(self));
}
Ref getnewargs_m(Obj self, Args a) {             // bytes___getnewargs___impl: Py_BuildValue("(y#)"), a new bytes of the octets
    noargs(a, "bytes.__getnewargs__");
    Ref copy = bytes_new(bytes_data(self));
    return tuple_new({copy.get()});
}
Ref str_dunder_m(Obj self, Args a) {
    dunder_args(self, a, "__str__", 0);
    return bytes_repr(self);
}

// ---- the Unicode errors (Objects/exceptions.c) ----
Ref unicode_field(Obj self, const char* name) {
    Obj v = exception_field(self, name);
    return v.is_unset() ? none_ref() : Ref::share(v);
}
template <int which>
Ref unicode_get(Obj self) {
    static constexpr std::array<const char*, 5> names{"encoding", "object", "start", "end", "reason"};
    if ((which == 2 || which == 3) && exception_field(self, names[static_cast<std::size_t>(which)]).is_unset())
        return Ref::steal(Obj::small(0));        // a Py_ssize_t of the struct: zero in an object __init__ never reached (RL-1325)
    return unicode_field(self, names[static_cast<std::size_t>(which)]);
}
// PyMember_SetOne over UnicodeError_members: encoding, object and reason are objects of any type, and deleting one leaves it
// NULL (it reads None); start and end are Py_ssize_t, so an int that fits, kept as that number, and never deleted
template <int which>
void unicode_set(Obj self, Obj value) {
    static constexpr std::array<const char*, 5> names{"encoding", "object", "start", "end", "reason"};
    if (which == 2 || which == 3) {
        if (value.is_unset()) raise_new("TypeError", "can't delete numeric/char attribute");
        if (!is_int(value)) raise_new("TypeError", "an integer is required");   // PyLong_AsSsize_t
        std::int64_t x;
        if (!int_fits_i64(value, x)) raise_new("OverflowError", "Python int too large to convert to C ssize_t");
        Ref exact = int_from_i64(x);
        set_exception_field(self, names[static_cast<std::size_t>(which)], exact.get());
        return;
    }
    set_exception_field(self, names[static_cast<std::size_t>(which)], value);
}
void set_unicode_args(Obj self, Args a) {
    std::vector<Obj> items(a.data, a.data + a.npos);
    Ref args = own(new Tuple);
    for (Obj v : items) {
        incref(v);
        static_cast<Tuple*>(args.get().object())->items.push_back(v);
    }
    set_exception_field(self, "args", args.get());
}
std::int64_t size_argument(Obj v) {                 // "n": PyNumber_Index, then PyLong_AsSsize_t, which words its own
    return ssize_arg(v);                            // OverflowError (review A89, RL-1305)
}
// a position as the struct holds it, a ssize_t (the immediates end at 2**62: review A89, RL-1306), and the one before
// the end as the C computes it
std::int64_t position_field(Obj self, const char* name) {
    std::int64_t x = 0;
    int_fits_i64(exception_field(self, name), x);
    return x;
}
std::string before(std::int64_t end) { return std::to_string(static_cast<std::int64_t>(static_cast<std::uint64_t>(end) - 1)); }
Ref unicode_error_init(Obj self, Args a, const char* name, bool decode) {
    if (a.nkw != 0) raise_new("TypeError", name_cut(type_of(self)->name, 200) + "() takes no keyword arguments");   // BaseException_init's: tp_name (RL-1172)
    set_unicode_args(self, a);
    if (a.npos != 5) raise_new("TypeError", "function takes exactly 5 arguments (" + std::to_string(a.npos) + " given)");
    if (as_str(a.pos(0)) == nullptr) raise_new("TypeError", parsed_argument_message("argument 1 must be str, not ", a.pos(0)));
    // "UUnnU" for the encode error; "UOnnU" for the decode error, whose second argument is any object to the parser: the two
    // indices are converted and the reason checked before the object is asked for its bytes (review A38, RL-867)
    if (!decode && as_str(a.pos(1)) == nullptr) raise_new("TypeError", parsed_argument_message("argument 2 must be str, not ", a.pos(1)));
    Ref start = int_from_i64(size_argument(a.pos(2)));   // "n": the two are C integers in the struct, so what the exception has
    Ref end = int_from_i64(size_argument(a.pos(3)));     // is their value as a plain int, whatever class the argument was of (RL-698)
    if (as_str(a.pos(4)) == nullptr) raise_new("TypeError", parsed_argument_message("argument 5 must be str, not ", a.pos(4)));
    // the decode error's object: a bytes, or the bytes of any simple buffer (PyObject_GetBuffer(PyBUF_SIMPLE): a memoryview's
    // own errors for one released or not contiguous; review A92, RL-1324)
    Ref object = Ref::share(a.pos(1));
    if (decode && !is_kind(a.pos(1), Kind::Bytes)) {
        if (is_memoryview(a.pos(1))) object = bytes_new(simple_view(a.pos(1)));
        else if (is_bytes_like(a.pos(1))) object = bytes_new(bytes_data(a.pos(1)));
        else raise_new("TypeError", "a bytes-like object is required, not '" + tp_name_100(a.pos(1)) + "'");
    }
    set_exception_field(self, "encoding", a.pos(0));
    set_exception_field(self, "object", object.get());
    set_exception_field(self, "start", start.get());
    set_exception_field(self, "end", end.get());
    set_exception_field(self, "reason", a.pos(4));
    return none_ref();
}
Ref encode_error_init(Obj self, Args a) { return unicode_error_init(self, a, "UnicodeEncodeError", false); }
Ref decode_error_init(Obj self, Args a) { return unicode_error_init(self, a, "UnicodeDecodeError", true); }
Ref translate_error_init(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", name_cut(type_of(self)->name, 200) + "() takes no keyword arguments");
    set_unicode_args(self, a);
    if (a.npos != 4) raise_new("TypeError", "function takes exactly 4 arguments (" + std::to_string(a.npos) + " given)");
    if (as_str(a.pos(0)) == nullptr) raise_new("TypeError", parsed_argument_message("argument 1 must be str, not ", a.pos(0)));
    Ref start = int_from_i64(size_argument(a.pos(1)));
    Ref end = int_from_i64(size_argument(a.pos(2)));
    if (as_str(a.pos(3)) == nullptr) raise_new("TypeError", parsed_argument_message("argument 4 must be str, not ", a.pos(3)));
    set_exception_field(self, "object", a.pos(0));
    set_exception_field(self, "start", start.get());
    set_exception_field(self, "end", end.get());
    set_exception_field(self, "reason", a.pos(3));
    return none_ref();
}
// PyObject_Str of a member, which says <NULL> of one that was deleted. The three __str__ hold the two strs until the text
// is made, and let the reason's go first: a str subclass's finaliser runs after the fields were read (review A92, RL-1326)
Ref member_str(Obj v) { return v.is_unset() ? str_new("<NULL>") : str_of(v); }
const std::string& text_of(const Ref& s) { return name_arg(s.get())->text; }
// The object as the three __str__ read it, after str() of the reason and the encoding (which may have changed it):
// check_unicode_error_attribute
Obj error_object(Obj self, bool as_bytes) {
    Obj object = exception_field(self, "object");
    if (object.is_unset()) raise_new("TypeError", "UnicodeError 'object' attribute is not set");
    if (as_bytes ? !is_kind(object, Kind::Bytes) : as_str(object) == nullptr)
        raise_new("TypeError", std::string("UnicodeError 'object' attribute must be a ") + (as_bytes ? "bytes" : "string"));
    return object;
}
std::string character_shown(const Str* object, std::int64_t start) {
    char32_t c = object->at(static_cast<std::size_t>(start));
    return c <= 0xFF ? "\\x" + hex_text(c, 2) : c <= 0xFFFF ? "\\u" + hex_text(c, 4) : "\\U" + hex_text(c, 8);
}
Ref encode_error_str(Obj self, Args a) {            // UnicodeEncodeError_str: the reason's str() first, then the encoding's
    dunder_args(self, a, "__str__", 0);            // a slot wrapper counts its arguments (RL-752)
    if (exception_field(self, "object").is_unset()) return str_new("");
    Ref encoding_str, reason_str;
    reason_str = member_str(exception_field(self, "reason"));
    encoding_str = member_str(exception_field(self, "encoding"));
    const std::string& reason = text_of(reason_str);
    const std::string& encoding = text_of(encoding_str);
    std::int64_t start = 0, end = 0;
    const Str* text = as_str(error_object(self, false));
    start = position_field(self, "start");
    end = position_field(self, "end");
    if (start >= 0 && start < static_cast<std::int64_t>(text->length) && end == start + 1)
        return str_new("'" + encoding + "' codec can't encode character '" + character_shown(text, start) + "' in position " + std::to_string(start) + ": " + reason);
    return str_new("'" + encoding + "' codec can't encode characters in position " + std::to_string(start) + "-" + before(end) + ": " + reason);
}
Ref decode_error_str(Obj self, Args a) {            // UnicodeDecodeError_str
    dunder_args(self, a, "__str__", 0);            // a slot wrapper counts its arguments (RL-752)
    if (exception_field(self, "object").is_unset()) return str_new("");
    Ref encoding_str, reason_str;
    reason_str = member_str(exception_field(self, "reason"));
    encoding_str = member_str(exception_field(self, "encoding"));
    const std::string& reason = text_of(reason_str);
    const std::string& encoding = text_of(encoding_str);
    std::int64_t start = 0, end = 0;
    Obj object = error_object(self, true);
    start = position_field(self, "start");
    end = position_field(self, "end");
    if (start >= 0 && start < static_cast<std::int64_t>(bytes_data(object).size()) && end == start + 1)
        return str_new("'" + encoding + "' codec can't decode byte 0x" + hex_text(u(bytes_data(object)[static_cast<std::size_t>(start)]), 2) +
                       " in position " + std::to_string(start) + ": " + reason);
    return str_new("'" + encoding + "' codec can't decode bytes in position " + std::to_string(start) + "-" + before(end) + ": " + reason);
}
Ref translate_error_str(Obj self, Args a) {         // UnicodeTranslateError_str
    dunder_args(self, a, "__str__", 0);            // a slot wrapper counts its arguments (RL-752)
    if (exception_field(self, "object").is_unset()) return str_new("");
    Ref reason_str = member_str(exception_field(self, "reason"));
    const std::string& reason = text_of(reason_str);
    std::int64_t start = 0, end = 0;
    const Str* text = as_str(error_object(self, false));
    start = position_field(self, "start");
    end = position_field(self, "end");
    if (start >= 0 && start < static_cast<std::int64_t>(text->length) && end == start + 1)
        return str_new("can't translate character '" + character_shown(text, start) + "' in position " + std::to_string(start) + ": " + reason);
    return str_new("can't translate characters in position " + std::to_string(start) + "-" + before(end) + ": " + reason);
}
void method(ClassObject* c, const char* name, NativeFn fn, Binding b = Binding::Method) {
    auto* f = new Builtin(name, fn, Obj{}, b);
    // The Unicode error classes are outside the builtin_types startup pass.
    if (b == Binding::Method && cpython_attribute_kind(c, name) == "wrapper_descriptor") f->cls = types().wrapper_descriptor;
    f->owner = c;
    f->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(f));
}
template <int which>
void unicode_getset(ClassObject* c, const char* name) {
    auto* member = new GetSet(name, c, unicode_get<which>, unicode_set<which>);
    member->deletable = true;                    // unicode_set says which of them can be
    c->attrs.set(intern(name), Obj::of(member));
}
}  // namespace
Ref bytes_from_iterator(Obj it, Obj source) {    // _PyBytes_FromIterator: the iterator is the caller's, the hint its source's
    const std::int64_t hint = length_hint(source);
    return bytes_new(from_iterator(it, "bytes must be in range(0, 256)", hint));
}
// PyUnicode_AsUTF8AndSize: a str with a lone surrogate has no UTF-8, and its strict codec's UnicodeEncodeError is raised
// (a type's name, which CPython converts for tp_name: RL-1121)
void require_utf8(Obj text) { (void)encode_utf8(as_str(text), text, "strict"); }

// ---- what the operators and the rest of the runtime call ----
CodecHooks& codec_hooks() {
    static CodecHooks hooks;
    return hooks;
}
void ensure_codecs() {
    if (!codec_hooks().text_encode.get().is_unset()) return;
    Ref name = str_new("_codecs");
    import_module_level(name.get(), Obj{}, Obj{}, Obj{}, 0);
    if (codec_hooks().text_encode.get().is_unset()) throw NotImplemented("the codec registry (_codecs gave the runtime no hooks)");
}
Ref bytes_new(std::string_view s) {               // an empty one, and each of one byte, is one object (bytes_empty, characters)
    if (s.size() > 1) return own(new BytesObject(Kind::Bytes, std::string(s)));
    static std::array<Ref, 257> shared;
    std::size_t at = s.empty() ? 256 : u(s[0]);
    if (shared[at].get().is_unset()) shared[at] = own(new BytesObject(Kind::Bytes, std::string(s)));
    return Ref::share(shared[at].get());
}
Obj bytes_constant(const char* data, std::size_t size) { return bytes_new(std::string_view(data, size)).release(); }
Ref bytes_repr(Obj v) {                           // PyBytes_Repr, and bytearray's around it
    const std::string& s = bytes_data(v);
    bool single = s.find('\'') != std::string::npos, dbl = s.find('"') != std::string::npos;
    char quote = single && !dbl ? '"' : '\'';
    std::string out = "b";
    out += quote;
    for (char c : s) {
        if (c == quote || c == '\\') { out += '\\'; out += c; }
        else if (c == '\t') out += "\\t";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (u(c) < 0x20 || u(c) >= 0x7F) out += "\\x" + hex_text(u(c), 2);
        else out += c;
    }
    out += quote;
    return str_new(is_bytearray(v) ? type_of(v)->name + "(" + out + ")" : out);   // bytearray_repr: the class's name
}
Ref bytes_getitem(Obj self, Obj key) {
    const std::string& s = bytes_data(self);
    const char* kind = is_bytearray(self) ? "bytearray" : "byte";
    if (is_kind(key, Kind::Slice)) {
        SliceBounds unpacked = slice_unpack(key);   // a bytearray's length as the bounds' __index__ left it (RL-1169)
        auto [start, stop, step, n] = slice_adjust(unpacked, static_cast<std::int64_t>(s.size()));
        if (exact_bytes(self) && start == 0 && step == 1 && n == static_cast<std::int64_t>(s.size())) return Ref::share(self);
        std::string out;
        for (std::int64_t k = 0, at = start; k < n; ++k, at += step) out += s[static_cast<std::size_t>(at)];
        return make_like(self, out);
    }
    std::size_t i = byte_index(key, s, is_bytearray(self) ? "bytearray index out of range" : "index out of range", kind);
    return small(u(bytes_data(self)[i]));
}
bool bytes_contains(Obj self, Obj item) {         // _Py_bytes_contains
    std::int64_t v = 0;
    bool number = has_index(item);
    if (number) {
        try {
            v = clipped_index(item);                  // PyNumber_AsSsize_t(arg, NULL)
        } catch (const PyError&) {
            number = false;
        }
    }
    if (!number) return bytes_data(self).find(buffer_of(item)) != std::string::npos;
    if (v < 0 || v >= 256) raise_new("ValueError", "byte must be in range(0, 256)");
    return bytes_data(self).find(static_cast<char>(v)) != std::string::npos;
}
Ref bytes_compare(CmpOp op, Obj a, Obj b) {
    int c = bytes_data(a).compare(bytes_data(b));
    switch (op) {
        case CmpOp::Eq: return yes_no(c == 0);
        case CmpOp::Ne: return yes_no(c != 0);
        case CmpOp::Lt: return yes_no(c < 0);
        case CmpOp::Le: return yes_no(c <= 0);
        case CmpOp::Gt: return yes_no(c > 0);
        default: return yes_no(c >= 0);
    }
}
Ref bytes_concat(Obj a, Obj b) {                  // bytes_concat, bytearray_concat
    if ((!is_bytes_like(b) && !is_memoryview(b) && type_lookup(type_of(b), BELLA_NAME("__buffer__")).is_unset()) || (is_memoryview(b) && !view_simple_ok(b)))
        raise_new("TypeError", "can't concat " + tp_name_100(b) + " to " + tp_name_100(a));   // the two types' names, a subclass's its own (RL-1302)
    std::string_view right = buffer_of(b);
    if (!is_bytearray(a)) {                       // an empty side: the other, when it is an exact bytes (the left side asked first)
        if (bytes_data(a).empty() && exact_bytes(b)) return Ref::share(b);
        if (right.empty() && exact_bytes(a)) return Ref::share(a);
    }
    std::string out = bytes_data(a);
    out += right;
    return make_like(a, out);
}
void bytes_iadd(Obj a, Obj b) {
    if ((!is_bytes_like(b) && !is_memoryview(b) && type_lookup(type_of(b), BELLA_NAME("__buffer__")).is_unset()) || (is_memoryview(b) && !view_simple_ok(b)))
        raise_new("TypeError", "can't concat " + tp_name_100(b) + " to " + tp_name_100(a));
    std::string copy(buffer_of(b));
    // bytearray_iconcat holds other's buffer while it resizes self: `a += a` is a resize under its own export (RL-1135)
    auto* self = static_cast<BytesObject*>(a.object());
    if (b == a) ++self->exports;
    struct Held {
        BytesObject* o;
        bool on;
        ~Held() { if (on) --o->exports; }
    } held{self, b == a};
    can_resize(a, self->data.size() + copy.size());
    bytes_data(a) += copy;
}
Ref bytes_repeat(Obj self, std::int64_t count, bool in_place) {
    const std::string& s = bytes_data(self);
    // the size checked by division before it is multiplied (review A83, RL-1284: the product had wrapped for a count near
    // 2**62): bytes_repeat says OverflowError, bytearray_repeat and bytearray_irepeat MemoryError
    if (count > 0 && s.size() > static_cast<std::size_t>(PTRDIFF_MAX) / static_cast<std::size_t>(count)) {
        if (is_kind(self, Kind::ByteArray)) raise_no_memory();
        raise_new("OverflowError", "repeated bytes are too long");
    }
    if (exact_bytes(self) && (count == 1 || s.empty())) return count <= 0 ? bytes_new("") : Ref::share(self);
    // bytearray_irepeat: PyByteArray_Resize asks _canresize before it allocates (review A91, RL-1314)
    if (in_place) can_resize(self, count > 0 ? s.size() * static_cast<std::size_t>(count) : 0);
    std::string out;
    if (count > 0 && !s.empty()) {                   // nothing to copy from an empty one, whatever the count
        std::size_t total = s.size() * static_cast<std::size_t>(count);
        out.reserve(total);                          // MemoryError where the host has no such memory (D-37)
        if (total > (std::size_t{1} << 32)) throw NotImplemented("a bytes object of over 4 GB");   // and where it has
        for (std::int64_t i = 0; i < count; ++i) out += s;
    }
    if (in_place) {
        can_resize(self, out.size());
        bytes_data(self) = std::move(out);
        return Ref::share(self);
    }
    return make_like(self, out);
}
Ref str_from_bytes(Obj source, Obj encoding, Obj errors) {   // str(b, encoding, errors): PyUnicode_FromEncodedObject
    if ((!is_bytes_like(source) && !is_memoryview(source)) || (is_memoryview(source) && !view_simple_ok(source)))
        raise_new("TypeError", "decoding to str: need a bytes-like object, " + name_cut(type_of(source)->name, 80) + " found");
    std::string copy = is_memoryview(source) ? std::string(simple_view(source)) : bytes_data(source);
    std::optional<std::string> enc, err;
    if (!encoding.is_unset()) enc.emplace(c_string(encoding));
    if (!errors.is_unset()) err.emplace(c_string(errors));
    return decode_with(copy, enc ? &*enc : nullptr, err ? &*err : nullptr);
}

std::string utf8_with_errors(Obj text, const char* errors) { return encode_utf8(as_str(text), text, errors); }
Ref unicode_decode(std::string_view s, const std::string* encoding, const std::string* errors) { return decode_with(s, encoding, errors); }

void init_bytes() {
    destroyer(Kind::Bytes) = [](Object* o) { delete static_cast<BytesObject*>(o); };
    destroyer(Kind::ByteArray) = [](Object* o) { delete static_cast<BytesObject*>(o); };
    Types& t = types();
    auto* make = new Builtin("__new__", bytes_new_m, Obj::of(t.bytes), Binding::Function);
    make->owner = t.bytes;
    make->flags |= IMMORTAL;
    t.bytes->attrs.set(BELLA_NAME("__new__"), Obj::of(make));
    make = new Builtin("__new__", bytearray_new_m, Obj::of(t.bytearray), Binding::Function);
    make->owner = t.bytearray;
    make->flags |= IMMORTAL;
    t.bytearray->attrs.set(BELLA_NAME("__new__"), Obj::of(make));
    for (ClassObject* c : {t.bytes, t.bytearray}) {
        method(c, "__str__", str_dunder_m);
        method(c, "decode", decode_m);
        method(c, "find", find_m<false>);
        method(c, "rfind", find_m<true>);
        method(c, "index", index_m<false>);
        method(c, "rindex", index_m<true>);
        method(c, "count", count_m);
        method(c, "startswith", tailmatch_m<false>);
        method(c, "endswith", tailmatch_m<true>);
        method(c, "lower", map_m<to_lower>);
        method(c, "upper", map_m<to_upper>);
        method(c, "swapcase", swapcase_m);
        method(c, "capitalize", capitalize_m);
        method(c, "title", title_m);
        method(c, "isalpha", all_m<is_alpha>);
        method(c, "isdigit", all_m<is_digit>);
        method(c, "isspace", all_m<is_space>);
        method(c, "isalnum", all_m<is_alnum>);
        method(c, "isascii", isascii_m);
        method(c, "islower", islower_m);
        method(c, "isupper", isupper_m);
        method(c, "istitle", istitle_m);
        method(c, "strip", strip_m<2>);
        method(c, "lstrip", strip_m<0>);
        method(c, "rstrip", strip_m<1>);
        method(c, "split", split_m);
        method(c, "rsplit", rsplit_m);
        method(c, "splitlines", splitlines_m);
        method(c, "partition", partition_m<false>);
        method(c, "rpartition", partition_m<true>);
        method(c, "join", join_m);
        method(c, "replace", replace_m);
        method(c, "ljust", pad_m<0>);
        method(c, "rjust", pad_m<1>);
        method(c, "center", pad_m<2>);
        method(c, "zfill", zfill_m);
        method(c, "expandtabs", expandtabs_m);
        method(c, "removeprefix", removeprefix_m);
        method(c, "removesuffix", removesuffix_m);
        method(c, "translate", translate_m);
        method(c, "maketrans", maketrans_m, Binding::Function);
        method(c, "hex", hex_m);
        method(c, "fromhex", fromhex_m, Binding::ClassMethod);
    }
    method(t.bytes, "__bytes__", bytes_dunder_m);
    method(t.bytes, "__buffer__", buffer_m);
    method(t.bytearray, "__buffer__", buffer_m);
    method(t.bytearray, "__release_buffer__", release_buffer_m);
    method(t.bytes, "__getnewargs__", getnewargs_m);
    method(t.bytearray, "__init__", bytearray_init_m);
    method(t.bytearray, "__setitem__", setitem_m);
    method(t.bytearray, "__delitem__", delitem_m);
    method(t.bytearray, "__iadd__", iadd_m);
    method(t.bytearray, "__imul__", imul_m);
    method(t.bytearray, "append", append_m);
    method(t.bytearray, "extend", extend_m);
    method(t.bytearray, "insert", insert_m);
    method(t.bytearray, "pop", pop_m);
    method(t.bytearray, "__reduce__", reduce_m);
    method(t.bytearray, "__reduce_ex__", reduce_ex_m);
    method(t.bytearray, "remove", remove_m);
    method(t.bytearray, "reverse", reverse_m);
    method(t.bytearray, "clear", clear_m);
    method(t.bytearray, "copy", copy_m);
    method(t.bytearray, "resize", resize_m);
    method(t.bytearray, "take_bytes", take_bytes_m);
    t.bytearray->attrs.set(BELLA_NAME("__hash__"), None());
    method(t.str, "encode", str_encode_m);

    ClassObject* enc = exception_class("UnicodeEncodeError");
    method(enc, "__init__", encode_error_init);
    method(enc, "__str__", encode_error_str);
    ClassObject* dec = exception_class("UnicodeDecodeError");
    method(dec, "__init__", decode_error_init);
    method(dec, "__str__", decode_error_str);
    for (ClassObject* c : {enc, dec}) {
        unicode_getset<0>(c, "encoding");
        unicode_getset<1>(c, "object");
        unicode_getset<2>(c, "start");
        unicode_getset<3>(c, "end");
        unicode_getset<4>(c, "reason");
    }
    ClassObject* trans = exception_class("UnicodeTranslateError");
    method(trans, "__init__", translate_error_init);
    method(trans, "__str__", translate_error_str);
    unicode_getset<0>(trans, "encoding");        // the three share PyUnicodeErrorObject: a translate error's is never set, and reads None
    unicode_getset<1>(trans, "object");
    unicode_getset<2>(trans, "start");
    unicode_getset<3>(trans, "end");
    unicode_getset<4>(trans, "reason");
}

// ---- _codecs.py's primitive: the codecs here, by name, and what it keeps of an exception ----
Ref i_codecs_call(Obj, Args a) {
    const std::string& name = name_arg(a.pos(0))->text;
    Args r{a.data + 1, a.npos - 1, nullptr, 0};
    if (name == "name_capi") {                   // (): _PyUnicode_GetNameCAPI, before the handler reads its exception
        unicode_name_capi();
        return none_ref();
    }
    if (name == "charname") {                    // (code point): the name C API's getname, None for none
        std::string found;
        return unicode_name(static_cast<std::uint32_t>(r.pos(0).small_value()), found) ? str_new(found) : none_ref();
    }
    if (name == "decode") {                      // (codec, bytes, errors or None, final): (str, consumed)
        std::string data = bytes_data(r.pos(1));
        std::string errors = r.pos(2) == None() ? "strict" : name_arg(r.pos(2))->text;
        bool final = truth(r.pos(3));
        const std::string& codec = name_arg(r.pos(0))->text;
        std::size_t consumed = data.size();
        Ref text = codec == "utf-8" ? decode_utf8(data, errors, final ? nullptr : &consumed)
                 : codec == "utf-7" ? decode_utf7(data, errors, final ? nullptr : &consumed)
                 : codec == "unicode_escape" ? decode_unicode_escape(data, errors, final ? nullptr : &consumed)
                 : codec == "raw_unicode_escape" ? decode_raw_unicode_escape(data, errors, final ? nullptr : &consumed)
                 : codec == "ascii" ? decode_ascii(data, errors) : decode_latin1(data);
        return tuple_new({text.get(), Obj::small(static_cast<std::int64_t>(consumed))});
    }
    if (name == "encode") {                      // (codec, str, errors or None): bytes
        const std::string& codec = name_arg(r.pos(0))->text;
        std::string errors = r.pos(2) == None() ? "strict" : name_arg(r.pos(2))->text;
        const Str* s = as_str(r.pos(1));
        if (codec == "unicode_escape") return bytes_new(encode_unicode_escape(s));   // these two write every character: no handler is asked
        if (codec == "raw_unicode_escape") return bytes_new(encode_raw_unicode_escape(s));
        if (codec == "utf-7") return bytes_new(encode_utf7(s));
        return bytes_new(codec == "utf-8" ? encode_utf8(s, r.pos(1), errors) : encode_ucs1(s, r.pos(1), codec == "ascii" ? 128 : 256, errors));
    }
    if (name == "escape_decode") {               // (bytes, errors or None): bytes
        std::string data = bytes_data(r.pos(0));
        if (r.pos(1) == None()) return bytes_new(decode_bytes_escape(data, nullptr));
        std::string errors = name_arg(r.pos(1))->text;
        return bytes_new(decode_bytes_escape(data, &errors));
    }
    if (name == "escape_encode") return bytes_new(encode_bytes_escape(bytes_data(r.pos(0))));   // (bytes): bytes
    if (name == "charmap_build") return charmap_build(as_str(r.pos(0)));   // (a str that is not empty): a dict, or (the map's bytes, count2, count3)
    if (name == "charmap_decode") {              // (bytes, errors or None, a mapping that is not None): str
        std::string data = bytes_data(r.pos(0));
        std::string errors = r.pos(1) == None() ? "strict" : name_arg(r.pos(1))->text;
        return decode_charmap(data, errors, r.pos(2));
    }
    if (name == "charmap_encode") {              // (str, errors or None, a mapping or None, an encoding map's bytes or None, its count2): bytes
        std::string errors = r.pos(1) == None() ? "strict" : name_arg(r.pos(1))->text;
        CharmapTarget target{r.pos(2)};
        if (r.pos(3) != None()) {
            const std::string& trie = bytes_data(r.pos(3));
            if (trie.size() < 32) raise_new("SystemError", "an encoding map of fewer than 32 bytes");
            target.trie = reinterpret_cast<const unsigned char*>(trie.data());
            target.trie_size = trie.size();
            target.count2 = static_cast<std::size_t>(r.pos(4).small_value());
        }
        return bytes_new(encode_charmap(as_str(r.pos(0)), r.pos(0), errors, target));
    }
    if (name == "decode_wide") {                 // ("utf-16" or "utf-32", bytes, errors or None, byteorder, final): (str, consumed, byteorder)
        std::string data = bytes_data(r.pos(1));
        std::string errors = r.pos(2) == None() ? "strict" : name_arg(r.pos(2))->text;
        int order = static_cast<int>(r.pos(3).small_value());
        bool final = truth(r.pos(4));
        std::size_t consumed = data.size();       // overwritten unless final
        Ref text = name_arg(r.pos(0))->text == "utf-16" ? decode_utf16(data, errors, &order, final ? nullptr : &consumed)
                                                      : decode_utf32(data, errors, &order, final ? nullptr : &consumed);
        return tuple_new({text.get(), Obj::small(static_cast<std::int64_t>(consumed)), Obj::small(order)});
    }
    if (name == "encode_wide") {                 // ("utf-16" or "utf-32", str, errors or None, byteorder): bytes
        std::string errors = r.pos(2) == None() ? "strict" : name_arg(r.pos(2))->text;
        int order = static_cast<int>(r.pos(3).small_value());
        return bytes_new(encode_utf_wide(as_str(r.pos(1)), r.pos(1), errors, order, name_arg(r.pos(0))->text == "utf-16" ? 2 : 4));
    }
    if (name == "buffer") return bytes_new(buffer_of(r.pos(0)));   // PyObject_GetBuffer: the bytes of a bytes-like object
    if (name == "field") {                       // (exc, name, default): what the exception holds, raw
        Obj v = exception_field(r.pos(0), name_arg(r.pos(1))->text.c_str());
        return Ref::share(v.is_unset() ? r.pos(2) : v);
    }
    if (name == "builtin") {                     // PyCFunction_NewEx(def, NULL, NULL): a built-in function of no module
        r.pos(0).object()->cls = types().builtin;
        setattr(r.pos(0), BELLA_NAME("__module__"), None());
        return none_ref();
    }
    if (name == "refuse") throw NotImplemented(name_arg(r.pos(0))->text);
    if (name == "hooks") {                       // (text_encode, text_decode, unknown_handler, start, lookup_text, lookup)
        codec_hooks().text_encode = Ref::share(r.pos(0));
        codec_hooks().text_decode = Ref::share(r.pos(1));
        codec_hooks().unknown_handler = Ref::share(r.pos(2));
        codec_hooks().start = Ref::share(r.pos(3));
        codec_hooks().lookup_text = Ref::share(r.pos(4));
        codec_hooks().lookup = Ref::share(r.pos(5));
        return none_ref();
    }
    throw NotImplemented("_codecs primitive " + name);
}

// PyUnicode_EncodeFSDefault: the file system's encoding is UTF-8, its error handler surrogateescape (D-15)
Ref fs_encode(Obj text) {
    static const std::string utf8 = "utf-8", errors = "surrogateescape";
    return encode_with(text, &utf8, &errors);
}
// textio.c's encodefuncs, by EncodeFunc's place: _PyUnicode_AsASCIIString, _PyUnicode_AsLatin1String, _PyUnicode_AsUTF8String,
// _PyUnicode_EncodeUTF16 and _PyUnicode_EncodeUTF32 with their byte orders (1 big, -1 little, 0 the BOM and the machine's)
Ref textio_encode(Obj text, int encodefunc, const std::string& errors) {
    const Str* s = as_str(text);
    switch (encodefunc) {
        case ENCODE_ASCII: return bytes_new(encode_ucs1(s, text, 128, errors));
        case ENCODE_LATIN1: return bytes_new(encode_ucs1(s, text, 256, errors));
        case ENCODE_UTF8: return bytes_new(encode_utf8(s, text, errors));
        case ENCODE_UTF16BE: return bytes_new(encode_utf_wide(s, text, errors, 1, 2));
        case ENCODE_UTF16LE: return bytes_new(encode_utf_wide(s, text, errors, -1, 2));
        case ENCODE_UTF16: return bytes_new(encode_utf_wide(s, text, errors, 0, 2));
        case ENCODE_UTF32BE: return bytes_new(encode_utf_wide(s, text, errors, 1, 4));
        case ENCODE_UTF32LE: return bytes_new(encode_utf_wide(s, text, errors, -1, 4));
        case ENCODE_UTF32: return bytes_new(encode_utf_wide(s, text, errors, 0, 4));
        default: throw std::logic_error("textio_encode: no such encodefunc");
    }
}

}  // namespace bella
