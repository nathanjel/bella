// _json's walks in C++ (Modules/_json.c of 3.15.2), behind runtime/prelude/_json.py. The prelude keeps the module's types
// (Scanner and Encoder: their arguments, their members) and raise_errmsg, which imports json.decoder; it hands each walk
// here what the C's object holds. Here are the escapes (encode_basestring, encode_basestring_ascii and the encoder's fast
// paths), scanstring_unicode, the scanner's walk (scan_once_unicode and what it calls) and the encoder's
// (encoder_listencode_obj and what it calls), each in the C's shape, with its messages, its notes and the order in which it
// lets go of what it holds. A walk recurses here as the C's does, on a few hundred bytes of stack a level where the
// prelude's compiled Python took two kilobytes (Question 70's cost item), and checks the stack where the C calls
// _Py_EnterRecursiveCall, with its words.
#include "bella/runtime.hpp"

#include <cmath>
#include <cstdint>
#include <string>

namespace bella {
namespace {
constexpr char HEX[] = "0123456789abcdef";       // Py_hexdigits

inline bool plain_dict(Obj v) { return is_exact_dict(v) || is_exact_frozendict(v); }   // PyAnyDict_CheckExact
inline bool space(char32_t c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }   // IS_WHITESPACE

// Py_TYPE(v)->tp_name as "%.Ns" writes it
std::string tp_name(Obj v, std::size_t n) {
    const std::string& name = type_of(v)->name;
    return name.size() > n ? name.substr(0, n) : name;
}

// %R: the characters of what PyObject_Repr gave (a subclass of str's instance read as its data; RL-748's class)
std::string repr_text(Obj v) {
    Ref r = repr_of(v);
    return name_arg(r.get())->text;
}

// _PyErr_FormatNote(text) and the return of the error: the note's text is made while the error is pending, so a repr of the
// program's that runs for it sees what is handled around the call, not this error; a note that cannot be made (its repr, or
// add_note, raised) is an error of its own with the first as its context (_PyErr_ChainExceptions1). Called in the handler of
// the error, which goes on as it is.
[[noreturn]] [[gnu::noinline]] [[gnu::cold]] void raise_noted(const PyError& error, std::string text, Obj shown = Obj{}) {
    Ref second;
    try {
        if (!shown.is_unset()) text += repr_text(shown);
        Ref note = str_new(text);                // BaseException_add_note itself, not an override (A14 #4)
        static const Obj add_note = type_lookup(exception_class("BaseException"), BELLA_NAME("add_note"));
        Ref r = invoke(add_note, {error.exc.get(), note.get()});
    } catch (const PyError& failed) {
        second = failed.exc;
    }
    if (!second.get().is_unset()) {
        set_exception_field(second.get(), "__context__", error.exc.get());
        reraise_as_is(second.get());
    }
    rethrow(error);
}

// The notes the walk adds, their text made here, out of the walk's frames
[[noreturn]] [[gnu::noinline]] [[gnu::cold]] void raise_item_noted(const PyError& error, Obj seq, std::size_t i) {
    raise_noted(error, "when serializing " + fully_qualified_name(type_of(seq)) + " item " + std::to_string(i));   // %T item %zd
}
[[noreturn]] [[gnu::noinline]] [[gnu::cold]] void raise_key_noted(const PyError& error, Obj dct, Obj key) {
    raise_noted(error, "when serializing " + fully_qualified_name(type_of(dct)) + " item ", key);   // %T item %R
}
[[noreturn]] [[gnu::noinline]] [[gnu::cold]] void raise_object_noted(const PyError& error, Obj obj) {
    raise_noted(error, "when serializing " + fully_qualified_name(type_of(obj)) + " object");   // %T object
}

// ---- the escapes: ascii_escape_unicode and escape_unicode, into the writer
inline void hex4(std::string& out, char32_t c) {
    out += HEX[(c >> 12) & 0xf];
    out += HEX[(c >> 8) & 0xf];
    out += HEX[(c >> 4) & 0xf];
    out += HEX[c & 0xf];
}
inline void ascii_escape_unichar(std::string& out, char32_t c) {
    out += '\\';
    switch (c) {
        case '\\': out += '\\'; return;
        case '"': out += '"'; return;
        case '\b': out += 'b'; return;
        case '\f': out += 'f'; return;
        case '\n': out += 'n'; return;
        case '\r': out += 'r'; return;
        case '\t': out += 't'; return;
        default: break;
    }
    if (c >= 0x10000) {                          // a UTF-16 surrogate pair
        out += 'u';
        hex4(out, 0xD7C0 + (c >> 10));           // Py_UNICODE_HIGH_SURROGATE
        out += '\\';
        c = 0xDC00 + (c & 0x3FF);                // Py_UNICODE_LOW_SURROGATE
    }
    out += 'u';
    hex4(out, c);
}
inline bool s_char(char32_t c) { return c >= ' ' && c <= '~' && c != '\\' && c != '"'; }   // S_CHAR
void escape_ascii(std::string& out, const Str* s) {
    out += '"';
    if (s->ascii) {                              // its units are its bytes: a run of S_CHARs at a time
        const std::string& t = s->text;
        for (std::size_t i = 0, n = t.size(); i < n;) {
            std::size_t j = i;
            while (j < n && s_char(static_cast<unsigned char>(t[j]))) ++j;
            out.append(t, i, j - i);
            if (j < n) ascii_escape_unichar(out, static_cast<unsigned char>(t[j++]));
            i = j;
        }
    } else {
        for (std::size_t i = 0; i < s->length; ++i) {
            char32_t c = s->at(i);
            if (s_char(c)) out += static_cast<char>(c);
            else ascii_escape_unichar(out, c);
        }
    }
    out += '"';
}
inline bool unescaped(unsigned char b) { return b >= 0x20 && b != '"' && b != '\\'; }   // every byte of a character past ASCII too
void escape_unicode(std::string& out, const Str* s) {
    out += '"';
    const std::string& t = s->text;              // UTF-8: what needs escaping is ASCII, and a byte of anything else is 0x80 or more
    for (std::size_t i = 0, n = t.size(); i < n;) {
        std::size_t j = i;
        while (j < n && unescaped(static_cast<unsigned char>(t[j]))) ++j;
        out.append(t, i, j - i);
        if (j == n) break;
        auto c = static_cast<unsigned char>(t[j++]);
        out += '\\';
        switch (c) {
            case '\\': out += '\\'; break;
            case '"': out += '"'; break;
            case '\b': out += 'b'; break;
            case '\f': out += 'f'; break;
            case '\n': out += 'n'; break;
            case '\r': out += 'r'; break;
            case '\t': out += 't'; break;
            default:
                out += "u00";
                out += HEX[(c >> 4) & 0xf];
                out += HEX[c & 0xf];
        }
        i = j;
    }
    out += '"';
}

// ---- the scanner
// raise_errmsg: the prelude's, which imports json.decoder and raises its JSONDecodeError(msg, s, end)
[[noreturn]] [[gnu::noinline]] [[gnu::cold]] void raise_errmsg(Obj errmsg, const char* msg, Obj pystr, std::int64_t end) {
    Ref m = str_new(msg), at = int_from_i64(end);
    Ref r = invoke(errmsg, {m.get(), pystr, at.get()});
    raise_new("SystemError", "_json's raise_errmsg returned");
}
// raise_stop_iteration: StopIteration(idx), with what is handled around the call as its context
[[noreturn]] [[gnu::noinline]] [[gnu::cold]] void raise_stop_iteration(std::int64_t idx) {
    Ref value = int_from_i64(idx);
    Ref exc = invoke(Obj::of(exception_class("StopIteration")), {value.get()});
    raise(exc.get());
}
// PyUnicode_Substring(pystr, a, b): an exact str of the characters
Ref substring(const Str* s, std::int64_t a, std::int64_t b) {
    if (s->ascii) return str_new(std::string_view(s->text).substr(static_cast<std::size_t>(a), static_cast<std::size_t>(b - a)));
    std::u32string cps;
    cps.reserve(static_cast<std::size_t>(b - a));
    for (std::int64_t i = a; i < b; ++i) cps += s->at(static_cast<std::size_t>(i));
    return str_from_codepoints(cps);
}
inline char32_t at(const Str* s, std::int64_t i) { return s->at(static_cast<std::size_t>(i)); }
int hex_digit(char32_t d) {
    if (d >= '0' && d <= '9') return static_cast<int>(d - '0');
    if (d >= 'a' && d <= 'f') return static_cast<int>(d - 'a' + 10);
    if (d >= 'A' && d <= 'F') return static_cast<int>(d - 'A' + 10);
    return -1;
}
// scanstring_unicode: the string that starts after the quote at end - 1, and where it ends (*next_end_ptr)
Ref scanstring(Obj errmsg, Obj pystr, const Str* s, std::int64_t end, bool strict, std::int64_t& next_end) {
    auto len = static_cast<std::int64_t>(s->length);
    std::int64_t begin = end - 1;
    if (end < 0 || len < end) raise_new("ValueError", "end is out of bounds");
    std::u32string written;                      // the writer, once an escape is met
    bool writing = false;
    while (true) {
        char32_t c = 0;
        std::int64_t next = end;
        for (; next < len; ++next) {             // the end of the string or the next escape
            c = at(s, next);
            if (c == '"' || c == '\\') break;
            if (c <= 0x1f && strict) raise_errmsg(errmsg, "Invalid control character at", pystr, next);
        }
        if (c == '"') {
            if (!writing) {                      // the fast path: no escape so far
                next_end = next + 1;
                return substring(s, end, next);
            }
        } else if (c != '\\') {
            raise_errmsg(errmsg, "Unterminated string starting at", pystr, begin);
        } else {
            writing = true;
        }
        for (std::int64_t i = end; i < next; ++i) written += at(s, i);
        ++next;
        if (c == '"') {
            end = next;
            break;
        }
        if (next == len) raise_errmsg(errmsg, "Unterminated string starting at", pystr, begin);
        c = at(s, next);
        if (c != 'u') {                          // the escapes of one character
            end = next + 1;
            switch (c) {
                case '"': case '\\': case '/': break;
                case 'b': c = '\b'; break;
                case 'f': c = '\f'; break;
                case 'n': c = '\n'; break;
                case 'r': c = '\r'; break;
                case 't': c = '\t'; break;
                default: c = 0;
            }
            if (c == 0) raise_errmsg(errmsg, "Invalid \\escape", pystr, end - 2);
        } else {
            c = 0;
            ++next;
            end = next + 4;
            if (end > len) raise_errmsg(errmsg, "Invalid \\uXXXX escape", pystr, next - 1);
            for (; next < end; ++next) {         // four hex digits
                int d = hex_digit(at(s, next));
                if (d < 0) raise_errmsg(errmsg, "Invalid \\uXXXX escape", pystr, end - 5);
                c = (c << 4) | static_cast<char32_t>(d);
            }
            // a surrogate pair (the C reads the backslash and the u with next++ in its condition)
            if (c >= 0xD800 && c <= 0xDBFF && end + 6 < len && at(s, next) == '\\' && at(s, next + 1) == 'u') {
                next += 2;
                char32_t c2 = 0;
                end += 6;
                for (; next < end; ++next) {
                    int d = hex_digit(at(s, next));
                    if (d < 0) raise_errmsg(errmsg, "Invalid \\uXXXX escape", pystr, end - 5);
                    c2 = (c2 << 4) | static_cast<char32_t>(d);
                }
                if (c2 >= 0xDC00 && c2 <= 0xDFFF) c = 0x10000 + (((c - 0xD800) << 10) | (c2 - 0xDC00));
                else end -= 6;
            }
        }
        written += c;
    }
    next_end = end;
    return str_from_codepoints(written);
}

struct Scanner {                                 // PyScannerObject's fields, and what the call adds
    Obj pystr;                                   // the string as given: raise_errmsg's (a subclass's instance as it is)
    const Str* s;                                // its characters
    bool strict;
    Obj object_hook, object_pairs_hook, array_hook, parse_float, parse_int, parse_constant;
    Obj errmsg;                                  // the prelude's raise_errmsg
    Dict* memo;                                  // a key read twice is one object
};

Ref scan_once(Scanner& s, std::int64_t idx, std::int64_t& next_idx);

inline std::int64_t skip(const Str* str, std::int64_t idx, std::int64_t end_idx) {
    while (idx <= end_idx && space(at(str, idx))) ++idx;
    return idx;
}

// _parse_object_unicode: idx is the first character after the brace
Ref parse_object(Scanner& s, std::int64_t idx, std::int64_t& next_idx) {
    const Str* str = s.s;
    std::int64_t end_idx = static_cast<std::int64_t>(str->length) - 1;
    bool has_pairs_hook = s.object_pairs_hook != None();
    Ref rval = has_pairs_hook ? list_new({}) : dict_new();
    Ref val, key;                                // bail: key, then val, then rval
    std::int64_t next = 0;
    idx = skip(str, idx, end_idx);
    if (idx > end_idx || at(str, idx) != '}') {
        while (true) {
            if (idx > end_idx || at(str, idx) != '"')
                raise_errmsg(s.errmsg, "Expecting property name enclosed in double quotes", s.pystr, idx);
            key = scanstring(s.errmsg, s.pystr, str, idx + 1, s.strict, next);
            Obj memokey = dict_get(s.memo, key.get());   // PyDict_SetDefaultRef: an exact str's hash and equality, nothing of the program's
            if (memokey.is_unset()) dict_set(s.memo, key.get(), key.get());
            else key = Ref::share(memokey);
            idx = skip(str, next, end_idx);
            if (idx > end_idx || at(str, idx) != ':') raise_errmsg(s.errmsg, "Expecting ':' delimiter", s.pystr, idx);
            idx = skip(str, idx + 1, end_idx);
            val = scan_once(s, idx, next);
            if (has_pairs_hook) {
                Ref item = tuple_new({key.get(), val.get()});   // _PyTuple_FromPairSteal
                key = Ref{};
                val = Ref{};
                list_append(rval.get(), item.get());
            } else {
                dict_set(static_cast<Dict*>(rval.get().object()), key.get(), val.get());
                key = Ref{};
                val = Ref{};
            }
            idx = skip(str, next, end_idx);
            if (idx <= end_idx && at(str, idx) == '}') break;
            if (idx > end_idx || at(str, idx) != ',') raise_errmsg(s.errmsg, "Expecting ',' delimiter", s.pystr, idx);
            std::int64_t comma_idx = idx;
            idx = skip(str, idx + 1, end_idx);
            if (idx <= end_idx && at(str, idx) == '}')
                raise_errmsg(s.errmsg, "Illegal trailing comma before end of object", s.pystr, comma_idx);
        }
    }
    next_idx = idx + 1;
    Obj hook = has_pairs_hook ? s.object_pairs_hook : s.object_hook;
    if (hook != None()) {                        // object_pairs_hook(pairs), else object_hook(dict)
        Ref r = invoke(hook, {rval.get()});
        rval = Ref{};
        return r;
    }
    return rval;
}

// _parse_array_unicode: idx is the first character after the bracket
Ref parse_array(Scanner& s, std::int64_t idx, std::int64_t& next_idx) {
    const Str* str = s.s;
    std::int64_t end_idx = static_cast<std::int64_t>(str->length) - 1;
    Ref rval = list_new({});
    Ref val;                                     // bail: val, then rval
    std::int64_t next = 0;
    idx = skip(str, idx, end_idx);
    if (idx > end_idx || at(str, idx) != ']') {
        while (true) {
            val = scan_once(s, idx, next);
            list_append(rval.get(), val.get());
            val = Ref{};
            idx = skip(str, next, end_idx);
            if (idx <= end_idx && at(str, idx) == ']') break;
            if (idx > end_idx || at(str, idx) != ',') raise_errmsg(s.errmsg, "Expecting ',' delimiter", s.pystr, idx);
            std::int64_t comma_idx = idx;
            idx = skip(str, idx + 1, end_idx);
            if (idx <= end_idx && at(str, idx) == ']')
                raise_errmsg(s.errmsg, "Illegal trailing comma before end of array", s.pystr, comma_idx);
        }
    }
    if (idx > end_idx || at(str, idx) != ']') raise_errmsg(s.errmsg, "Expecting value", s.pystr, end_idx);
    next_idx = idx + 1;
    if (s.array_hook != None()) {
        Ref r = invoke(s.array_hook, {rval.get()});
        rval = Ref{};
        return r;
    }
    return rval;
}

// _parse_constant: parse_constant("NaN"), and the rest; the name is an interned str
Ref parse_constant(Scanner& s, const char* constant, std::int64_t idx, std::int64_t& next_idx) {
    Ref cstr = Ref::share(Obj::of(intern(constant)));
    Ref rval = invoke(s.parse_constant, {cstr.get()});
    next_idx = idx + static_cast<std::int64_t>(std::char_traits<char>::length(constant));
    return rval;
}

inline bool digit(char32_t c) { return c >= '0' && c <= '9'; }

// _match_number_unicode: an int, or a float, or what parse_int or parse_float makes of the text
Ref match_number(Scanner& s, std::int64_t start, std::int64_t& next_idx) {
    const Str* str = s.s;
    std::int64_t end_idx = static_cast<std::int64_t>(str->length) - 1;
    std::int64_t idx = start;
    bool is_float = false;
    if (at(str, idx) == '-') {                   // a sign, not at the end
        ++idx;
        if (idx > end_idx) raise_stop_iteration(start);
    }
    if (at(str, idx) >= '1' && at(str, idx) <= '9') {   // the integer's digits, not starting with 0
        ++idx;
        while (idx <= end_idx && digit(at(str, idx))) ++idx;
    } else if (at(str, idx) == '0') {
        ++idx;
    } else {
        raise_stop_iteration(start);
    }
    if (idx < end_idx && at(str, idx) == '.' && digit(at(str, idx + 1))) {   // a fraction
        is_float = true;
        idx += 2;
        while (idx <= end_idx && digit(at(str, idx))) ++idx;
    }
    if (idx < end_idx && (at(str, idx) == 'e' || at(str, idx) == 'E')) {   // an exponent, or back
        std::int64_t e_start = idx;
        ++idx;
        if (idx < end_idx && (at(str, idx) == '-' || at(str, idx) == '+')) ++idx;
        while (idx <= end_idx && digit(at(str, idx))) ++idx;
        if (digit(at(str, idx - 1))) is_float = true;
        else idx = e_start;
    }
    Obj custom_func = Obj{};
    if (is_float && s.parse_float != Obj::of(types().float_)) custom_func = s.parse_float;
    else if (!is_float && s.parse_int != Obj::of(types().int_)) custom_func = s.parse_int;
    Ref rval;
    if (!custom_func.is_unset()) {
        Ref numstr = substring(str, start, idx);
        rval = invoke(custom_func, {numstr.get()});
    } else {
        std::string numstr;                      // straight to ASCII: what was matched is ASCII
        numstr.reserve(static_cast<std::size_t>(idx - start));
        for (std::int64_t i = start; i < idx; ++i) numstr += static_cast<char>(at(str, i));
        if (is_float) {                          // PyFloat_FromString: a value out of range is an infinity, no error
            const char* end = nullptr;
            double v = string_to_double(numstr.data(), numstr.data() + numstr.size(), end);
            rval = float_ref(v);
        } else {
            rval = int_from_decimal_text(numstr);   // PyLong_FromString, with the limit of digits
        }
    }
    next_idx = idx;
    return rval;
}

// scan_once_unicode: one term of any kind at idx (the object's and the array's walks inlined here: out of line, a level
// of nesting took 304 bytes where it takes 256)
Ref scan_once(Scanner& s, std::int64_t idx, std::int64_t& next_idx) {
    const Str* str = s.s;
    auto length = static_cast<std::int64_t>(str->length);
    if (idx < 0) raise_new("ValueError", "idx cannot be negative");
    if (idx >= length) raise_stop_iteration(idx);
    auto follows = [&](const char* word, std::int64_t n) {   // idx + n < length, and the n characters after idx are word's
        if (idx + n >= length) return false;
        for (std::int64_t k = 1; k <= n; ++k)
            if (at(str, idx + k) != static_cast<unsigned char>(word[k - 1])) return false;
        return true;
    };
    switch (at(str, idx)) {
        case '"':
            return scanstring(s.errmsg, s.pystr, str, idx + 1, s.strict, next_idx);
        case '{':
            check_native_stack(" while decoding a JSON object from a unicode string");
            return parse_object(s, idx + 1, next_idx);
        case '[':
            check_native_stack(" while decoding a JSON array from a unicode string");
            return parse_array(s, idx + 1, next_idx);
        case 'n':
            if (follows("ull", 3)) {
                next_idx = idx + 4;
                return none_ref();
            }
            break;
        case 't':
            if (follows("rue", 3)) {
                next_idx = idx + 4;
                return Ref::steal(boolean(true));
            }
            break;
        case 'f':
            if (follows("alse", 4)) {
                next_idx = idx + 5;
                return Ref::steal(boolean(false));
            }
            break;
        case 'N':
            if (follows("aN", 2)) return parse_constant(s, "NaN", idx, next_idx);
            break;
        case 'I':
            if (follows("nfinity", 7)) return parse_constant(s, "Infinity", idx, next_idx);
            break;
        case '-':
            if (follows("Infinity", 8)) return parse_constant(s, "-Infinity", idx, next_idx);
            break;
        default:
            break;
    }
    return match_number(s, idx, next_idx);
}

// ---- the encoder
struct Encoder {                                 // PyEncoderObject's fields, and the call's writer and indent cache
    Obj markers;                                 // a dict, or None
    Obj defaultfn, encoder, indent, key_separator, item_separator;
    bool sort_keys, skipkeys, allow_nan;
    int fast;                                    // write_escaped_ascii 1, write_escaped_unicode 2; 0: the encoder is called
    Obj cache;                                   // the indent cache, a list; Unset when indent is None
    std::string out;                             // the writer
};

void encode_obj(Encoder& e, Obj obj, std::int64_t level);

// PyUnicodeWriter_WriteStr: an exact str as it is, anything else through str()
void write_str(Encoder& e, Obj v) {
    if (is_exact_str(v)) {
        e.out += name_arg(v)->text;
        return;
    }
    Ref text = str_of(v);
    e.out += name_arg(text.get())->text;
}

// encoder_encode_float: PyFloat_AS_DOUBLE, no comparison of a subclass's (A14 #1)
Ref encode_float(const Encoder& e, Obj obj) {
    double i = float_value(obj);
    if (!std::isfinite(i)) {
        if (!e.allow_nan) raise_new("ValueError", "Out of range float values are not JSON compliant: " + repr_text(obj));
        return Ref::share(Obj::of(intern(i > 0 ? "Infinity" : i < 0 ? "-Infinity" : "NaN")));
    }
    return str_new(float_text(i));
}

[[gnu::noinline]] void write_float(Encoder& e, Obj obj) {
    Ref encoded = encode_float(e, obj);
    e.out += name_arg(encoded.get())->text;
}

// encoder_write_string: the fast paths read a str's own data; the encoder of the program's is called
void write_string(Encoder& e, Obj obj) {
    if (e.fast == 1) return escape_ascii(e.out, name_arg(obj));
    if (e.fast == 2) return escape_unicode(e.out, name_arg(obj));
    Ref encoded = invoke(e.encoder, {obj});
    if (!is_kind(encoded.get(), Kind::Str)) raise_new("TypeError", "encoder() must return a string, not " + tp_name(encoded.get(), 80));
    write_str(e, encoded.get());
}

// PyUnicode_Concat(left, right): the two texts, never a subclass's __add__ or __radd__ (review F17 #12); left is a str here
Ref concat(Obj left, Obj right) {
    if (!is_kind(right, Kind::Str)) raise_new("TypeError", "can only concatenate str (not \"" + tp_name(right, 200) + "\") to str");
    return str_new(name_arg(left)->text + name_arg(right)->text);
}

// get_item_separator, filling the cache a level at a time (update_indent_cache)
Obj item_separator(Encoder& e, std::int64_t level) {
    auto& cache = static_cast<List*>(e.cache.object())->items;
    if (static_cast<std::size_t>(level * 2) > cache.size()) {
        Ref newline_indent = concat(cache[static_cast<std::size_t>((level - 1) * 2)], e.indent);
        Ref separator_indent = concat(e.item_separator, newline_indent.get());
        list_append(e.cache, separator_indent.get());
        list_append(e.cache, newline_indent.get());
    }
    return static_cast<List*>(e.cache.object())->items[static_cast<std::size_t>(level * 2 - 1)];
}
void write_newline_indent(Encoder& e, std::int64_t level) {
    Ref newline_indent = Ref::share(static_cast<List*>(e.cache.object())->items[static_cast<std::size_t>(level * 2)]);
    write_str(e, newline_indent.get());
}

// PyLong_FromVoidPtr(obj): the key a container has in markers, which is id(obj)
Ref marker_key(Obj obj) { return object_id(obj); }
Dict* markers_dict(const Encoder& e) { return static_cast<Dict*>(e.markers.object()); }
// PyDict_Contains, PyDict_SetItem: the dict's own, whatever its class has (RL-684)
Ref enter_marker(const Encoder& e, Obj obj) {
    if (e.markers == None()) return Ref{};
    Ref ident = marker_key(obj);
    if (!dict_get(markers_dict(e), ident.get()).is_unset()) raise_new("ValueError", "Circular reference detected");
    dict_set(markers_dict(e), ident.get(), obj);
    return ident;
}
// PyDict_DelItem: KeyError if the program took it out meanwhile
void leave_marker(const Encoder& e, Ref& ident) {
    if (ident.get().is_unset()) return;
    if (!dict_del(markers_dict(e), ident.get())) {
        Ref exc = invoke(Obj::of(exception_class("KeyError")), {ident.get()});
        raise(exc.get());
    }
    ident = Ref{};
}

// encoder_listencode_list (a function of its own: inlined in encode_obj, its locals would make every level's frame theirs).
// PySequence_Fast: an exact list or tuple is the object itself, its size read again at every step and
// an item what it holds then; anything else is iterated into a list first (A14 #3), of its iterator, with no length asked (RL-661)
[[gnu::noinline]] void encode_list(Encoder& e, Obj seq, std::int64_t level) {
    Ref fast = sequence_fast(seq, "encoder_listencode_list needs a sequence");
    Ref ident;                                   // bail: ident, then fast
    auto size = [&] { return is_kind(fast.get(), Kind::List) ? static_cast<List*>(fast.get().object())->items.size()
                                                             : static_cast<Tuple*>(fast.get().object())->items.size(); };
    if (size() == 0) {
        fast = Ref{};
        e.out += "[]";
        return;
    }
    ident = enter_marker(e, seq);
    e.out += '[';
    Obj separator = e.item_separator;
    if (!e.cache.is_unset()) {
        ++level;
        separator = item_separator(e, level);
        write_newline_indent(e, level);
    }
    for (std::size_t i = 0; i < size(); ++i) {
        Ref obj = Ref::share(is_kind(fast.get(), Kind::List) ? static_cast<List*>(fast.get().object())->items[i]
                                                             : static_cast<Tuple*>(fast.get().object())->items[i]);
        if (i) write_str(e, separator);
        try {
            encode_obj(e, obj.get(), level);
        } catch (const PyError& error) {
            raise_item_noted(error, seq, i);
        }
    }                                            // the item is let go of before the size is read again (RL-835)
    leave_marker(e, ident);
    if (!e.cache.is_unset()) {
        --level;
        write_newline_indent(e, level);
    }
    e.out += ']';
}

// encoder_encode_key_value
// a key as a str: itself, or its text; Unset for a key skipped
[[gnu::noinline]] Ref key_string(const Encoder& e, Obj key) {
    if (is_kind(key, Kind::Str)) return Ref::share(key);
    if (is_float(key)) return encode_float(e, key);
    if (key == boolean(true) || key == boolean(false) || key == None())   // before the int: True and False are 1 and 0
        return Ref::share(Obj::of(intern(key == boolean(true) ? "true" : key == boolean(false) ? "false" : "null")));
    if (is_int(key)) return str_new(big_text(key));   // PyLong_Type.tp_repr
    if (e.skipkeys) return Ref{};
    raise_new("TypeError", "keys must be str, int, float, bool or None, not " + tp_name(key, 100));
}
void encode_key_value(Encoder& e, bool& first, Obj dct, Obj key, Obj value, std::int64_t level, Obj separator) {
    Ref keystr = key_string(e, key);
    if (keystr.get().is_unset()) return;
    if (first) {
        first = false;
        if (!e.cache.is_unset()) write_newline_indent(e, level);
    } else {
        write_str(e, separator);
    }
    write_string(e, keystr.get());
    keystr = Ref{};
    write_str(e, e.key_separator);
    try {
        encode_obj(e, value, level);
    } catch (const PyError& error) {
        raise_key_noted(error, dct, key);
    }
}

// PyMapping_Items for what is not an exact dict or frozendict (method_output_as_list): what items() returned if it is an exact
// list, else its iterator listed, what the method returned let go of once its iterator is had (RL-857)
Ref mapping_items(Obj dct) {
    if (plain_dict(dct)) {                       // PyDict_Items
        Ref items = list_new({});
        auto* d = static_cast<Dict*>(dct.object());
        for (auto& entry : d->entries) {
            if (entry.key.is_unset()) continue;
            Ref pair = tuple_new({entry.key, entry.value});
            list_append(items.get(), pair.get());
        }
        return items;
    }
    Ref output = invoke(getattr(dct, BELLA_NAME("items")).get(), {});
    if (is_exact_list(output.get())) return output;
    Ref it;
    try {
        it = iter(output.get());
    } catch (const PyError& error) {
        if (!isinstance(error.exc.get(), exception_class("TypeError"))) rethrow(error);
        raise_new("TypeError", fully_qualified_name(type_of(dct)) + ".items() must return an iterable, not " +
                                   fully_qualified_name(type_of(output.get())));
    }
    output = Ref{};
    Ref result = list_new({});
    list_extend(result.get(), it.get());
    return result;
}

// _encoder_iterate_mapping_lock_held over PyMapping_Items, sorted if asked: what is not an exact dict or frozendict, or any
// with sort_keys. The list is let go of when this returns, before the marker
[[gnu::noinline]] void encode_items(Encoder& e, bool& first, Obj dct, std::int64_t level, Obj separator) {
    Ref items = mapping_items(dct);
    if (e.sort_keys) list_sort_m(items.get(), Args{});
    // PyList_GET_SIZE and PyList_GET_ITEM; a pair's two slots (PyTuple_GET_ITEM), RL-682
    for (std::size_t i = 0; i < static_cast<List*>(items.get().object())->items.size(); ++i) {
        Ref item = Ref::share(static_cast<List*>(items.get().object())->items[i]);
        if (!is_kind(item.get(), Kind::Tuple) || static_cast<Tuple*>(item.get().object())->items.size() != 2)
            raise_new("ValueError", "items must return 2-tuples");
        const auto& pair = static_cast<Tuple*>(item.get().object())->items;
        encode_key_value(e, first, dct, pair[0], pair[1], level, separator);
    }                                            // the item is let go of before the size is read again (RL-835)
}

// encoder_listencode_dict (a function of its own, as encode_list: a level of the walk is the frames of the two)
[[gnu::noinline]] void encode_dict(Encoder& e, Obj dct, std::int64_t level) {
    if (static_cast<Dict*>(dct.object())->used == 0) {   // PyDict_GET_SIZE: the dict's own count, no __len__ of a subclass's
        e.out += "{}";
        return;
    }
    Ref ident = enter_marker(e, dct);
    e.out += '{';
    Obj separator = e.item_separator;
    if (!e.cache.is_unset()) {
        ++level;
        separator = item_separator(e, level);
    }
    bool first = true;
    if (e.sort_keys || !plain_dict(dct)) {
        encode_items(e, first, dct, level, separator);
    } else {                                     // PyDict_Next: the entries as they are at each step, an inserted one included (A14 #2)
        for (std::size_t pos = 0;;) {
            auto& entries = static_cast<Dict*>(dct.object())->entries;
            while (pos < entries.size() && entries[pos].key.is_unset()) ++pos;
            if (pos >= entries.size()) break;
            Ref value = Ref::share(entries[pos].value), key = Ref::share(entries[pos].key);   // the key goes first (review A49)
            ++pos;
            encode_key_value(e, first, dct, key.get(), value.get(), level, separator);
        }
    }
    leave_marker(e, ident);
    if (!e.cache.is_unset() && !first) {
        --level;
        write_newline_indent(e, level);
    }
    e.out += '}';
}

// what is none of JSON's: default(obj), encoded in its place
[[gnu::noinline]] void encode_other(Encoder& e, Obj obj, std::int64_t level) {
    Ref ident = enter_marker(e, obj);
    Ref newobj = invoke(e.defaultfn, {obj});
    check_native_stack(" while encoding a JSON object");
    try {
        encode_obj(e, newobj.get(), level);
    } catch (const PyError& error) {
        newobj = Ref{};                          // let go of before the note is made
        raise_object_noted(error, obj);
    }
    newobj = Ref{};
    leave_marker(e, ident);
}

// encoder_listencode_obj
void encode_obj(Encoder& e, Obj obj, std::int64_t level) {
    if (obj == None()) e.out += "null";
    else if (obj == boolean(true)) e.out += "true";
    else if (obj == boolean(false)) e.out += "false";
    else if (is_kind(obj, Kind::Str)) write_string(e, obj);
    else if (is_int(obj)) e.out += big_text(obj);   // PyUnicodeWriter_WriteRepr, PyLong_Type.tp_repr: the int's own digits
    else if (is_float(obj)) write_float(e, obj);
    else if (is_kind(obj, Kind::List) || is_kind(obj, Kind::Tuple)) {
        check_native_stack(" while encoding a JSON object");
        encode_list(e, obj, level);
    } else if (is_kind(obj, Kind::Dict)) {       // PyAnyDict_Check: a frozendict too
        check_native_stack(" while encoding a JSON object");
        encode_dict(e, obj, level);
    } else {
        encode_other(e, obj, level);
    }
}

bool flag(Obj v) { return v == boolean(true); }
}  // namespace

// _json_escape(s, ascii): encode_basestring_ascii's and encode_basestring's new str of a str's own data
Ref i_json_escape(Obj, Args a) {
    positional_only(a, "_json_escape", 2, 2);
    std::string out;
    if (flag(a.pos(1))) escape_ascii(out, name_arg(a.pos(0)));
    else escape_unicode(out, name_arg(a.pos(0)));
    return str_new(out);
}

// _json_scanstring(s, end, strict, raise_errmsg): py_scanstring's (str, end)
Ref i_json_scanstring(Obj, Args a) {
    positional_only(a, "_json_scanstring", 4, 4);
    std::int64_t next_end = -1;
    Ref rval = scanstring(a.pos(3), a.pos(0), name_arg(a.pos(0)), index_value(a.pos(1)), flag(a.pos(2)), next_end);
    Ref end = int_from_i64(next_end);
    return tuple_new({rval.get(), end.get()});
}

// _json_scan(s, idx, strict, object_hook, object_pairs_hook, array_hook, parse_float, parse_int, parse_constant, raise_errmsg):
// scanner_call's (value, end), with a memo of its own; StopIteration(idx) where there is no term
Ref i_json_scan(Obj, Args a) {
    positional_only(a, "_json_scan", 10, 10);
    Scanner s{a.pos(0), name_arg(a.pos(0)), flag(a.pos(2)), a.pos(3), a.pos(4), a.pos(5), a.pos(6), a.pos(7), a.pos(8), a.pos(9), nullptr};
    Ref memo = dict_new();
    s.memo = static_cast<Dict*>(memo.get().object());
    std::int64_t next_idx = -1;
    Ref rval = scan_once(s, index_value(a.pos(1)), next_idx);
    memo = Ref{};
    Ref end = int_from_i64(next_idx);
    return tuple_new({rval.get(), end.get()});
}

// _json_encode(obj, markers, default, encoder, indent, key_separator, item_separator, sort_keys, skipkeys, allow_nan, fast,
// indent_cache): encoder_call's text, the cache a list made by the prelude (create_indent_cache) or None
Ref i_json_encode(Obj, Args a) {
    positional_only(a, "_json_encode", 12, 12);
    Encoder e{a.pos(1), a.pos(2), a.pos(3), a.pos(4), a.pos(5), a.pos(6), flag(a.pos(7)), flag(a.pos(8)), flag(a.pos(9)),
              static_cast<int>(index_value(a.pos(10))), a.pos(11) == None() ? Obj{} : a.pos(11), {}};
    encode_obj(e, a.pos(0), 0);
    return str_new(e.out);
}
}  // namespace bella
