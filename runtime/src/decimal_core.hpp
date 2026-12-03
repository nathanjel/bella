// The work Modules/_decimal/_decimal.c does with libmpdec 4.0.0 (runtime/vendor/mpdecimal-4.0.0, licence entry L-11), for
// the _decimal prelude (runtime/prelude/_decimal.py), which keeps the C module's rules: its argument parsing, its contexts and
// signals, which call it makes and when, every message. This file knows nothing of Bella's objects: a primitive takes and
// gives Values (none, bytes, a text, an int), so that runtime/src/decimal.cpp can serve it to the compiled prelude and a
// CPython extension of the tests (tools/decimal/) to the same prelude run under CPython, side by side with the C module.
//
// A Decimal is held as bytes, packed from the mpd_t the C module's object holds:
//   [0]       flags: MPD_NEG | MPD_INF | MPD_NAN | MPD_SNAN
//   [1..8]    exp, little-endian
//   [9..16]   digits
//   [17..24]  alloc, when the coefficient lives outside the object (mpd_isdynamic_data), else 0: what __sizeof__ adds
//   [25..]    the coefficient's words (mpd_uint_t, base 10**19), least significant first; none for a NaN without a payload
// Each result is computed into an mpd_t set up as PyDecType_New sets up the object's (four words in the object, the C's
// _Py_DEC_MINALLOC), by the same libmpdec calls in the same order, so that its allocation is the C module's too.
// A context is 32 bytes: prec, emax, emin (8 each), round, clamp (4 each), little-endian. Traps and flags stay in the
// prelude: libmpdec's quiet functions only report a status, which the prelude adds as dec_addstatus does.
#pragma once

#include <cctype>
#include <climits>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <stdexcept>
#include <string>
#include <vector>

#include "../vendor/mpdecimal-4.0.0/mpdecimal.h"

namespace deccore {

struct NoMemory {};                              // PyErr_NoMemory, where the C raises it itself
struct Misuse : std::logic_error {               // a primitive called with arguments it does not take: the prelude's own mistake
    using std::logic_error::logic_error;
};

struct Int {                                     // an int: its sign and magnitude, little-endian 64-bit words without a high zero word
    bool neg = false;
    std::vector<std::uint64_t> words;
};

struct Value {
    enum class Kind : std::uint8_t { None, Bytes, Text, Int };
    Kind kind = Kind::None;
    std::string data;                            // Bytes; Text as UTF-8
    Int integer;
    static Value none() { return {}; }
    static Value bytes(std::string s) {
        Value v;
        v.kind = Kind::Bytes;
        v.data = std::move(s);
        return v;
    }
    static Value text(std::string s) {
        Value v;
        v.kind = Kind::Text;
        v.data = std::move(s);
        return v;
    }
    static Value of(Int i) {
        Value v;
        v.kind = Kind::Int;
        v.integer = std::move(i);
        return v;
    }
    static Value of(std::int64_t x) {
        Int i;
        i.neg = x < 0;
        std::uint64_t m = i.neg ? std::uint64_t{0} - static_cast<std::uint64_t>(x) : static_cast<std::uint64_t>(x);
        if (m != 0) i.words.push_back(m);
        return of(std::move(i));
    }
};
using Values = std::vector<Value>;

// The primitives, by number (runtime/prelude/_decimal.py has the same table)
enum Op : int {
    // conversions
    FROM_TEXT = 1,                               // (ctx, text) -> (status, dec): PyDecType_FromCString
    FROM_TEXT_EXACT = 2,                         // (text) -> (status, dec): PyDecType_FromCStringExact
    FROM_INT = 3,                                // (ctx, int) -> (status, dec): dec_from_long
    FROM_INT_EXACT = 4,                          // (int) -> (status, dec): PyDecType_FromLongExact
    FROM_FLOAT_EXACT = 5,                        // (n, k, sign) -> (status, dec): PyDecType_FromFloatExact after as_integer_ratio
    FROM_FLOAT = 6,                              // (ctx, n, k, sign) -> (status, dec): PyDecType_FromFloat
    COPY = 7,                                    // (dec) -> (status, dec): PyDecType_FromDecimalExact's copy
    APPLY = 8,                                   // (ctx, dec) -> (status, dec): dec_apply
    SPECIAL = 9,                                 // (sign, type) -> dec: mpd_setspecial on a new object
    // unary, with a context: (ctx, a) -> (status, r)
    MINUS = 20, PLUS = 21, ABS = 22, EXP = 23, LN = 24, LOG10 = 25, NEXT_MINUS = 26, NEXT_PLUS = 27, REDUCE = 28, SQRT = 29,
    INVERT = 30, LOGB = 31, ROUND_TO_INT = 32, ROUND_TO_INTX = 33,
    // binary, with a context: (ctx, a, b) -> (status, r)
    ADD = 40, SUB = 41, MUL = 42, DIV = 43, REM = 44, DIVINT = 45, COMPARE = 46, COMPARE_SIGNAL = 47, MAX = 48, MAX_MAG = 49,
    MIN = 50, MIN_MAG = 51, NEXT_TOWARD = 52, REM_NEAR = 53, AND = 54, OR = 55, XOR = 56, ROTATE = 57, SCALEB = 58, SHIFT = 59,
    QUANTIZE = 60, POW = 61,
    // the rest
    FMA = 70,                                    // (ctx, a, b, c) -> (status, r)
    POWMOD = 71,                                 // (ctx, a, b, c) -> (status, r)
    DIVMOD = 72,                                 // (ctx, a, b) -> (status, q, r)
    COPY_SIGN = 73,                              // (a, b) -> (status, r)
    COPY_ABS = 74,                               // (a) -> (status, r)
    COPY_NEGATE = 75,                            // (a) -> (status, r)
    COMPARE_TOTAL = 76,                          // (a, b) -> r
    COMPARE_TOTAL_MAG = 77,                      // (a, b) -> r
    CMP = 78,                                    // (a, b) -> (status, -1 | 0 | 1 | 2): mpd_qcmp, 2 for INT_MAX (unordered)
    SAME_QUANTUM = 79,                           // (a, b) -> 0 | 1
    IS_NORMAL = 80,                              // (ctx, a) -> 0 | 1
    IS_SUBNORMAL = 81,                           // (ctx, a) -> 0 | 1
    NUMBER_CLASS = 82,                           // (ctx, a) -> text
    ROUND_DIGITS = 83,                           // (ctx, a, ndigits) -> (status, r): __round__ with ndigits
    TO_INT = 84,                                 // (ctx, a) -> (status, int): dec_as_long, the context's rounding
    COEFFICIENT = 85,                            // (a) -> int: the coefficient with a's sign, as an integer (as_integer_ratio)
    COEFF_DIGITS = 86,                           // (a) -> text | None: as_tuple's digits
    TO_SCI = 87,                                 // (a, caps) -> text: mpd_to_sci_size
    TO_ENG = 88,                                 // (a, caps) -> text: mpd_to_eng_size
    FORMAT = 89,                                 // (ctx, a, fmt, caps, nul_fill, override, dot, sep, grouping) -> (code, bytes | int | None)
    HASH = 90,                                   // (a) -> int: _dec_hash of a finite or infinite a
    VERSION = 91,                                // () -> text: mpd_version()
};

// FORMAT's codes: what __format__ does next
enum FormatCode : int { FORMAT_DONE = 0, FORMAT_FALLBACK = 1, FORMAT_BAD_OVERRIDE = 2, FORMAT_LIMITS = 3, FORMAT_BAD_LOCALE = 4,
                        FORMAT_BAD_CHAR = 5 };

namespace detail {
constexpr std::size_t HEADER = 25;
constexpr mpd_ssize_t MINALLOC = 4;              // _Py_DEC_MINALLOC

inline void init() {                             // _decimal_exec's part: libmpdec's allocation unit and a quiet trap handler
    static const bool done = [] {
        mpd_traphandler = [](mpd_context_t*) {};
        mpd_setminalloc(MINALLOC);
        return true;
    }();
    (void)done;
}

inline std::int64_t load_i64(const char* p) {
    std::uint64_t u = 0;
    for (int i = 7; i >= 0; --i) u = (u << 8) | static_cast<unsigned char>(p[i]);
    return static_cast<std::int64_t>(u);
}
inline std::int32_t load_i32(const char* p) {
    std::uint32_t u = 0;
    for (int i = 3; i >= 0; --i) u = (u << 8) | static_cast<unsigned char>(p[i]);
    return static_cast<std::int32_t>(u);
}
inline void store_i64(char* p, std::int64_t v) {
    auto u = static_cast<std::uint64_t>(v);
    for (int i = 0; i < 8; ++i) p[i] = static_cast<char>((u >> (8 * i)) & 0xff);
}

inline const std::string& bytes_arg(const Values& a, std::size_t i) {
    if (i >= a.size() || a[i].kind != Value::Kind::Bytes) throw Misuse("_decimal primitive: argument " + std::to_string(i) + " is no bytes");
    return a[i].data;
}
inline const std::string& text_arg(const Values& a, std::size_t i) {
    if (i >= a.size() || a[i].kind != Value::Kind::Text) throw Misuse("_decimal primitive: argument " + std::to_string(i) + " is no text");
    return a[i].data;
}
inline const Int& int_arg(const Values& a, std::size_t i) {
    if (i >= a.size() || a[i].kind != Value::Kind::Int) throw Misuse("_decimal primitive: argument " + std::to_string(i) + " is no int");
    return a[i].integer;
}
inline bool fits_i64(const Int& v, std::int64_t& out) {
    if (v.words.empty()) {
        out = 0;
        return true;
    }
    if (v.words.size() > 1) return false;
    std::uint64_t m = v.words[0];
    if (!v.neg && m <= static_cast<std::uint64_t>(INT64_MAX)) {
        out = static_cast<std::int64_t>(m);
        return true;
    }
    if (v.neg && m <= static_cast<std::uint64_t>(INT64_MAX) + 1) {
        out = static_cast<std::int64_t>(std::uint64_t{0} - m);
        return true;
    }
    return false;
}
inline std::int64_t small_arg(const Values& a, std::size_t i) {
    std::int64_t out = 0;
    if (!fits_i64(int_arg(a, i), out)) throw Misuse("_decimal primitive: argument " + std::to_string(i) + " is past 64 bits");
    return out;
}

inline mpd_context_t context_of(const Values& a, std::size_t i) {
    const std::string& s = bytes_arg(a, i);
    if (s.size() != 32) throw Misuse("_decimal primitive: a context is 32 bytes");
    mpd_context_t ctx{};
    ctx.prec = load_i64(s.data());
    ctx.emax = load_i64(s.data() + 8);
    ctx.emin = load_i64(s.data() + 16);
    ctx.traps = 0;
    ctx.status = 0;
    ctx.newtrap = 0;
    ctx.round = load_i32(s.data() + 24);
    ctx.clamp = load_i32(s.data() + 28);
    ctx.allcr = 1;
    return ctx;
}

// An operand: the packed decimal as an mpd_t of constant data
class Operand {
public:
    explicit Operand(const std::string& s) {
        if (s.size() < HEADER || (s.size() - HEADER) % 8 != 0) throw Misuse("_decimal primitive: no packed decimal");
        auto len = static_cast<mpd_ssize_t>((s.size() - HEADER) / 8);
        words_.assign(static_cast<std::size_t>(len > 0 ? len : 1), 0);
        if (len > 0) std::memcpy(words_.data(), s.data() + HEADER, static_cast<std::size_t>(len) * 8);
        m_.flags = static_cast<std::uint8_t>((static_cast<unsigned char>(s[0]) & (MPD_NEG | MPD_SPECIAL)) | MPD_STATIC | MPD_CONST_DATA);
        m_.exp = load_i64(s.data() + 1);
        m_.digits = load_i64(s.data() + 9);
        m_.len = len;
        m_.alloc = static_cast<mpd_ssize_t>(words_.size());
        m_.data = words_.data();
    }
    Operand(const Values& a, std::size_t i) : Operand(bytes_arg(a, i)) {}
    const mpd_t* get() const { return &m_; }

private:
    std::vector<mpd_uint_t> words_;
    mpd_t m_{};
};

// A result: as PyDecType_New leaves the object's mpd_t
class Result {
public:
    Result() {
        m_.flags = MPD_STATIC | MPD_STATIC_DATA;
        m_.exp = 0;
        m_.digits = 0;
        m_.len = 0;
        m_.alloc = MINALLOC;
        m_.data = inline_;
    }
    Result(const Result&) = delete;
    Result& operator=(const Result&) = delete;
    ~Result() { mpd_del(&m_); }                  // the data, when libmpdec moved it out; never the struct (MPD_STATIC)
    mpd_t* get() { return &m_; }
    std::string pack() const {
        std::string out(HEADER + static_cast<std::size_t>(m_.len) * 8, '\0');
        out[0] = static_cast<char>(m_.flags & (MPD_NEG | MPD_SPECIAL));
        store_i64(out.data() + 1, m_.exp);
        store_i64(out.data() + 9, m_.digits);
        store_i64(out.data() + 17, mpd_isdynamic_data(&m_) ? m_.alloc : 0);
        if (m_.len > 0) std::memcpy(out.data() + HEADER, m_.data, static_cast<std::size_t>(m_.len) * 8);
        return out;
    }
    Value value() const { return Value::bytes(pack()); }

private:
    mpd_uint_t inline_[MINALLOC] = {};
    mpd_t m_{};
};

class Temp {                                     // mpd_qnew's object, let go at the end of the scope
public:
    Temp() : p_(mpd_qnew()) {
        if (p_ == nullptr) throw NoMemory{};
    }
    explicit Temp(mpd_t* p) : p_(p) {
        if (p_ == nullptr) throw NoMemory{};
    }
    Temp(const Temp&) = delete;
    Temp& operator=(const Temp&) = delete;
    ~Temp() { mpd_del(p_); }
    mpd_t* get() { return p_; }

private:
    mpd_t* p_;
};

inline Value status_value(std::uint32_t status) { return Value::of(static_cast<std::int64_t>(status)); }

// CPython's digits (PyLong_SHIFT 30) of a magnitude, least significant first, at least one
inline std::vector<std::uint32_t> base30(const std::vector<std::uint64_t>& words) {
    std::size_t bits = 0;
    if (!words.empty()) bits = 64 * (words.size() - 1) + (64 - static_cast<std::size_t>(__builtin_clzll(words.back())));
    std::size_t n = (bits + 29) / 30;
    std::vector<std::uint32_t> out(n > 0 ? n : 1, 0);
    for (std::size_t i = 0; i < n; ++i) {
        std::size_t pos = 30 * i, w = pos / 64, off = pos % 64;
        std::uint64_t x = words[w] >> off;
        if (off > 34 && w + 1 < words.size()) x |= words[w + 1] << (64 - off);
        out[i] = static_cast<std::uint32_t>(x & ((std::uint64_t{1} << 30) - 1));
    }
    return out;
}

// dec_from_long: PyLong_Export gives an int64 where the value fits, else CPython's digits
inline void set_from_int(mpd_t* r, const Int& v, const mpd_context_t* ctx, std::uint32_t* status) {
    std::int64_t small = 0;
    if (fits_i64(v, small)) {
        mpd_qset_i64(r, small, ctx, status);
        return;
    }
    std::vector<std::uint32_t> digits = base30(v.words);
    mpd_qimport_u32(r, digits.data(), digits.size(), v.neg ? MPD_NEG : MPD_POS, std::uint32_t{1} << 30, ctx, status);
}

// An integral mpd_t as an int: mpd_qget_i64 where it fits, else the coefficient exported in base 2**16
inline Int int_of(const mpd_t* x) {
    std::uint32_t status = 0;
    std::int64_t small = mpd_qget_i64(x, &status);
    if (status == 0) return Value::of(small).integer;
    status = 0;
    std::uint16_t* digits = nullptr;
    std::size_t n = mpd_qexport_u16(&digits, 0, std::uint32_t{1} << 16, x, &status);
    if (n == SIZE_MAX) {
        mpd_free(digits);
        throw NoMemory{};
    }
    Int out;
    out.neg = mpd_isnegative(x);
    out.words.assign((n + 3) / 4, 0);
    for (std::size_t i = 0; i < n; ++i) out.words[i / 4] |= static_cast<std::uint64_t>(digits[i]) << (16 * (i % 4));
    mpd_free(digits);
    while (!out.words.empty() && out.words.back() == 0) out.words.pop_back();
    if (out.words.empty()) out.neg = false;
    return out;
}

// The text of an mpd_to_*_size call
inline Value text_of(char* s, mpd_ssize_t size) {
    if (size < 0) throw NoMemory{};
    std::string out(s, static_cast<std::size_t>(size));
    mpd_free(s);
    return Value::text(std::move(out));
}

// _dec_hash, for a finite or an infinite value (CONFIG_64, PyHASH_BITS 61)
inline std::int64_t hash_of(const mpd_t* v) {
    if (mpd_isspecial(v)) {
        if (mpd_isnan(v)) throw Misuse("_decimal primitive: HASH of a NaN");
        return std::int64_t{314159} * mpd_arith_sign(v);
    }
    mpd_uint_t p_data[1] = {2305843009213693951ULL};
    mpd_t p = {MPD_POS | MPD_STATIC | MPD_CONST_DATA, 0, 19, 1, 1, p_data};
    mpd_uint_t inv10_p_data[1] = {2075258708292324556ULL};
    mpd_t inv10_p = {MPD_POS | MPD_STATIC | MPD_CONST_DATA, 0, 19, 1, 1, inv10_p_data};
    mpd_uint_t ten_data[1] = {10};
    mpd_t ten = {MPD_POS | MPD_STATIC | MPD_CONST_DATA, 0, 2, 1, 1, ten_data};
    std::uint32_t status = 0;
    mpd_context_t maxctx;
    mpd_maxcontext(&maxctx);
    Temp exp_hash, tmp;
    mpd_ssize_t exp = v->exp;
    if (exp >= 0) {                              // 10**exp(v) % p
        mpd_qsset_ssize(tmp.get(), exp, &maxctx, &status);
        mpd_qpowmod(exp_hash.get(), &ten, tmp.get(), &p, &maxctx, &status);
    } else {                                     // inv10_p**(-exp(v)) % p
        mpd_qsset_ssize(tmp.get(), -exp, &maxctx, &status);
        mpd_qpowmod(exp_hash.get(), &inv10_p, tmp.get(), &p, &maxctx, &status);
    }
    if (!mpd_qcopy(tmp.get(), v, &status)) throw NoMemory{};   // hash = (int(v) * exp_hash) % p
    tmp.get()->exp = 0;
    mpd_set_positive(tmp.get());
    maxctx.prec = MPD_MAX_PREC + 21;
    maxctx.emax = MPD_MAX_EMAX + 21;
    maxctx.emin = MPD_MIN_EMIN - 21;
    mpd_qmul(tmp.get(), tmp.get(), exp_hash.get(), &maxctx, &status);
    mpd_qrem(tmp.get(), tmp.get(), &p, &maxctx, &status);
    std::int64_t result = mpd_qget_ssize(tmp.get(), &status);
    result = mpd_ispositive(v) ? result : -result;
    result = result == -1 ? -2 : result;
    if (status != 0) {
        if (status & MPD_Malloc_error) throw NoMemory{};
        throw Misuse("dec_hash: internal error: please report");
    }
    return result;
}

// dotsep_as_utf8: a locale's decimal point or separator of several bytes, or one past ASCII, read as one wide character
// (LC_CTYPE) and given as UTF-8; -1 when it is not one character, or the character where it is no code point UTF-8 has
inline int dotsep_as_utf8(const char* s, std::string& out) {
    wchar_t buf[2];
    std::size_t n = std::mbstowcs(buf, s, 2);
    if (n != 1) return -1;
    auto c = static_cast<std::uint32_t>(buf[0]);
    if (c > 0x10ffff || (c >= 0xd800 && c <= 0xdfff)) return static_cast<int>(c);
    out.clear();
    if (c < 0x80) {
        out += static_cast<char>(c);
    } else if (c < 0x800) {
        out += static_cast<char>(0xc0 | (c >> 6));
        out += static_cast<char>(0x80 | (c & 0x3f));
    } else if (c < 0x10000) {
        out += static_cast<char>(0xe0 | (c >> 12));
        out += static_cast<char>(0x80 | ((c >> 6) & 0x3f));
        out += static_cast<char>(0x80 | (c & 0x3f));
    } else {
        out += static_cast<char>(0xf0 | (c >> 18));
        out += static_cast<char>(0x80 | ((c >> 12) & 0x3f));
        out += static_cast<char>(0x80 | ((c >> 6) & 0x3f));
        out += static_cast<char>(0x80 | (c & 0x3f));
    }
    return 0;
}

// _decimal_Decimal___format___impl from mpd_parse_fmt_str to the decoded text (the prelude decodes the bytes)
inline Values format(const Values& a) {
    mpd_context_t ctx = context_of(a, 0);
    Operand dec(a, 1);
    std::string fmt = bytes_arg(a, 2);
    int caps = static_cast<int>(small_arg(a, 3));
    bool replace_fillchar = small_arg(a, 4) != 0;
    bool override = small_arg(a, 5) != 0;
    if (replace_fillchar && !fmt.empty()) fmt[0] = '_';   // NUL fill character: a valid UTF-8 character for the parser
    mpd_spec_t spec;
    if (!mpd_parse_fmt_str(&spec, fmt.c_str(), caps)) return {Value::of(FORMAT_FALLBACK), Value::none()};
    if (replace_fillchar) {                      // the placeholder: an invalid UTF-8 byte, so no separator's byte is taken for it
        spec.fill[0] = '\xff';
        spec.fill[1] = '\0';
    }
    std::string dot, sep, grouping;
    if (override) {                              // the values the override dict has, over localeconv's
        if (a.size() > 6 && a[6].kind == Value::Kind::Bytes) {
            dot = a[6].data;
            spec.dot = dot.c_str();
        }
        if (a.size() > 7 && a[7].kind == Value::Kind::Bytes) {
            sep = a[7].data;
            spec.sep = sep.c_str();
        }
        if (a.size() > 8 && a[8].kind == Value::Kind::Bytes) {
            grouping = a[8].data;
            spec.grouping = grouping.c_str();
        }
        if (mpd_validate_lconv(&spec) < 0) return {Value::of(FORMAT_BAD_OVERRIDE), Value::none()};
    } else {
        std::size_t n = std::strlen(spec.dot);
        if (n > 1 || (n == 1 && !isascii(static_cast<unsigned char>(spec.dot[0])))) {
            int got = dotsep_as_utf8(spec.dot, dot);
            if (got < 0) return {Value::of(FORMAT_BAD_LOCALE), Value::none()};
            if (got > 0) return {Value::of(FORMAT_BAD_CHAR), Value::of(static_cast<std::int64_t>(got))};
            spec.dot = dot.c_str();
        }
        n = std::strlen(spec.sep);
        if (n > 1 || (n == 1 && !isascii(static_cast<unsigned char>(spec.sep[0])))) {
            int got = dotsep_as_utf8(spec.sep, sep);
            if (got < 0) return {Value::of(FORMAT_BAD_LOCALE), Value::none()};
            if (got > 0) return {Value::of(FORMAT_BAD_CHAR), Value::of(static_cast<std::int64_t>(got))};
            spec.sep = sep.c_str();
        }
    }
    std::uint32_t status = 0;
    char* decstring = mpd_qformat_spec(dec.get(), &spec, &ctx, &status);
    if (decstring == nullptr) {
        if (status & MPD_Malloc_error) throw NoMemory{};
        return {Value::of(FORMAT_LIMITS), Value::none()};
    }
    std::size_t size = std::strlen(decstring);
    if (replace_fillchar)
        for (std::size_t i = 0; i < size; ++i)
            if (decstring[i] == '\xff') decstring[i] = '\0';
    std::string out(decstring, size);
    mpd_free(decstring);
    return {Value::of(FORMAT_DONE), Value::bytes(std::move(out))};
}

using Unary = void (*)(mpd_t*, const mpd_t*, const mpd_context_t*, std::uint32_t*);
using Binary = void (*)(mpd_t*, const mpd_t*, const mpd_t*, const mpd_context_t*, std::uint32_t*);

inline Unary unary_of(int op) {
    switch (op) {
    case MINUS: return mpd_qminus;
    case PLUS: return mpd_qplus;
    case ABS: return mpd_qabs;
    case EXP: return mpd_qexp;
    case LN: return mpd_qln;
    case LOG10: return mpd_qlog10;
    case NEXT_MINUS: return mpd_qnext_minus;
    case NEXT_PLUS: return mpd_qnext_plus;
    case REDUCE: return mpd_qreduce;
    case SQRT: return mpd_qsqrt;
    case INVERT: return mpd_qinvert;
    case LOGB: return mpd_qlogb;
    case ROUND_TO_INT: return mpd_qround_to_int;
    case ROUND_TO_INTX: return mpd_qround_to_intx;
    default: return nullptr;
    }
}
inline Binary binary_of(int op) {
    switch (op) {
    case ADD: return mpd_qadd;
    case SUB: return mpd_qsub;
    case MUL: return mpd_qmul;
    case DIV: return mpd_qdiv;
    case REM: return mpd_qrem;
    case DIVINT: return mpd_qdivint;
    case COMPARE:                                // these two answer an int as well, which _decimal.c ignores
        return [](mpd_t* r, const mpd_t* x, const mpd_t* y, const mpd_context_t* c, std::uint32_t* s) { mpd_qcompare(r, x, y, c, s); };
    case COMPARE_SIGNAL:
        return [](mpd_t* r, const mpd_t* x, const mpd_t* y, const mpd_context_t* c, std::uint32_t* s) { mpd_qcompare_signal(r, x, y, c, s); };
    case MAX: return mpd_qmax;
    case MAX_MAG: return mpd_qmax_mag;
    case MIN: return mpd_qmin;
    case MIN_MAG: return mpd_qmin_mag;
    case NEXT_TOWARD: return mpd_qnext_toward;
    case REM_NEAR: return mpd_qrem_near;
    case AND: return mpd_qand;
    case OR: return mpd_qor;
    case XOR: return mpd_qxor;
    case ROTATE: return mpd_qrotate;
    case SCALEB: return mpd_qscaleb;
    case SHIFT: return mpd_qshift;
    case QUANTIZE: return mpd_qquantize;
    case POW: return mpd_qpow;
    default: return nullptr;
    }
}

inline void arity(const Values& a, std::size_t n) {
    if (a.size() != n) throw Misuse("_decimal primitive: " + std::to_string(n) + " arguments expected");
}

// PyDecType_FromFloatExact's tail: n * 5**k, with the sign, at the exponent -k (as_integer_ratio's n / 2**k)
inline std::uint32_t float_exact(mpd_t* dec, const Int& n, std::int64_t k, int sign) {
    std::uint32_t status = 0;
    mpd_context_t maxctx;
    mpd_maxcontext(&maxctx);
    set_from_int(dec, n, &maxctx, &status);      // PyDecType_FromLongExact
    if (status & (MPD_Inexact | MPD_Rounded | MPD_Clamped)) mpd_seterror(dec, MPD_Invalid_operation, &status);
    status &= MPD_Errors;
    std::uint32_t more = 0;
    Temp d1, d2;
    mpd_qset_uint(d1.get(), 5, &maxctx, &more);
    mpd_qset_ssize(d2.get(), k, &maxctx, &more);
    mpd_qpow(d1.get(), d1.get(), d2.get(), &maxctx, &more);
    mpd_qmul(dec, dec, d1.get(), &maxctx, &more);   // result = n * 5**k
    mpd_set_sign(dec, static_cast<std::uint8_t>(sign));
    dec->exp = -k;                               // result = +- n * 5**k * 10**-k
    return status | more;
}
}  // namespace detail

// One primitive: the Values it gives (raises NoMemory and Misuse)
inline Values run(int op, const Values& a) {
    using namespace detail;
    init();
    if (Unary f = unary_of(op)) {
        arity(a, 2);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1);
        Result r;
        std::uint32_t status = 0;
        f(r.get(), x.get(), &ctx, &status);
        return {status_value(status), r.value()};
    }
    if (Binary f = binary_of(op)) {
        arity(a, 3);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1), y(a, 2);
        Result r;
        std::uint32_t status = 0;
        f(r.get(), x.get(), y.get(), &ctx, &status);
        return {status_value(status), r.value()};
    }
    switch (op) {
    case FROM_TEXT: {
        arity(a, 2);
        mpd_context_t ctx = context_of(a, 0);
        Result r;
        std::uint32_t status = 0;
        mpd_qset_string(r.get(), text_arg(a, 1).c_str(), &ctx, &status);
        return {status_value(status), r.value()};
    }
    case FROM_TEXT_EXACT: {
        arity(a, 1);
        mpd_context_t maxctx;
        mpd_maxcontext(&maxctx);
        Result r;
        std::uint32_t status = 0;
        mpd_qset_string(r.get(), text_arg(a, 0).c_str(), &maxctx, &status);
        if (status & (MPD_Inexact | MPD_Rounded | MPD_Clamped)) mpd_seterror(r.get(), MPD_Invalid_operation, &status);   // we want exact results
        status &= MPD_Errors;
        return {status_value(status), r.value()};
    }
    case FROM_INT: {
        arity(a, 2);
        mpd_context_t ctx = context_of(a, 0);
        Result r;
        std::uint32_t status = 0;
        set_from_int(r.get(), int_arg(a, 1), &ctx, &status);
        return {status_value(status), r.value()};
    }
    case FROM_INT_EXACT: {
        arity(a, 1);
        mpd_context_t maxctx;
        mpd_maxcontext(&maxctx);
        Result r;
        std::uint32_t status = 0;
        set_from_int(r.get(), int_arg(a, 0), &maxctx, &status);
        if (status & (MPD_Inexact | MPD_Rounded | MPD_Clamped)) mpd_seterror(r.get(), MPD_Invalid_operation, &status);
        status &= MPD_Errors;
        return {status_value(status), r.value()};
    }
    case FROM_FLOAT_EXACT: {
        arity(a, 3);
        Result r;
        std::uint32_t status = float_exact(r.get(), int_arg(a, 0), small_arg(a, 1), static_cast<int>(small_arg(a, 2)));
        return {status_value(status), r.value()};
    }
    case FROM_FLOAT: {                           // PyDecType_FromFloat: the exact value, then the context's finalising in place
        arity(a, 4);
        mpd_context_t ctx = context_of(a, 0);
        Result r;
        std::uint32_t status = float_exact(r.get(), int_arg(a, 1), small_arg(a, 2), static_cast<int>(small_arg(a, 3)));
        mpd_qfinalize(r.get(), &ctx, &status);
        return {status_value(status), r.value()};
    }
    case COPY: {
        arity(a, 1);
        Operand x(a, 0);
        Result r;
        std::uint32_t status = 0;
        mpd_qcopy(r.get(), x.get(), &status);
        return {status_value(status), r.value()};
    }
    case APPLY: {
        arity(a, 2);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1);
        Result r;
        std::uint32_t status = 0;
        mpd_qcopy(r.get(), x.get(), &status);
        mpd_qfinalize(r.get(), &ctx, &status);
        return {status_value(status), r.value()};
    }
    case SPECIAL: {
        arity(a, 2);
        Result r;
        mpd_setspecial(r.get(), static_cast<std::uint8_t>(small_arg(a, 0)), static_cast<std::uint8_t>(small_arg(a, 1)));
        return {r.value()};
    }
    case FMA:
    case POWMOD: {
        arity(a, 4);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1), y(a, 2), z(a, 3);
        Result r;
        std::uint32_t status = 0;
        if (op == FMA) mpd_qfma(r.get(), x.get(), y.get(), z.get(), &ctx, &status);
        else mpd_qpowmod(r.get(), x.get(), y.get(), z.get(), &ctx, &status);
        return {status_value(status), r.value()};
    }
    case DIVMOD: {
        arity(a, 3);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1), y(a, 2);
        Result q, r;
        std::uint32_t status = 0;
        mpd_qdivmod(q.get(), r.get(), x.get(), y.get(), &ctx, &status);
        return {status_value(status), q.value(), r.value()};
    }
    case COPY_SIGN: {
        arity(a, 2);
        Operand x(a, 0), y(a, 1);
        Result r;
        std::uint32_t status = 0;
        mpd_qcopy_sign(r.get(), x.get(), y.get(), &status);
        return {status_value(status), r.value()};
    }
    case COPY_ABS:
    case COPY_NEGATE: {
        arity(a, 1);
        Operand x(a, 0);
        Result r;
        std::uint32_t status = 0;
        if (op == COPY_ABS) mpd_qcopy_abs(r.get(), x.get(), &status);
        else mpd_qcopy_negate(r.get(), x.get(), &status);
        return {status_value(status), r.value()};
    }
    case COMPARE_TOTAL:
    case COMPARE_TOTAL_MAG: {
        arity(a, 2);
        Operand x(a, 0), y(a, 1);
        Result r;
        if (op == COMPARE_TOTAL) mpd_compare_total(r.get(), x.get(), y.get());
        else mpd_compare_total_mag(r.get(), x.get(), y.get());
        return {r.value()};
    }
    case CMP: {
        arity(a, 2);
        Operand x(a, 0), y(a, 1);
        std::uint32_t status = 0;
        int r = mpd_qcmp(x.get(), y.get(), &status);
        return {status_value(status), Value::of(static_cast<std::int64_t>(r == INT_MAX ? 2 : r))};
    }
    case SAME_QUANTUM: {
        arity(a, 2);
        Operand x(a, 0), y(a, 1);
        return {Value::of(static_cast<std::int64_t>(mpd_same_quantum(x.get(), y.get()) ? 1 : 0))};
    }
    case IS_NORMAL:
    case IS_SUBNORMAL: {
        arity(a, 2);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1);
        bool r = op == IS_NORMAL ? mpd_isnormal(x.get(), &ctx) : mpd_issubnormal(x.get(), &ctx);
        return {Value::of(static_cast<std::int64_t>(r ? 1 : 0))};
    }
    case NUMBER_CLASS: {
        arity(a, 2);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1);
        return {Value::text(mpd_class(x.get(), &ctx))};
    }
    case ROUND_DIGITS: {                         // __round__(ndigits): quantize to 1E-ndigits
        arity(a, 3);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1);
        std::int64_t y = small_arg(a, 2);
        mpd_uint_t dq[1] = {1};
        mpd_t q = {MPD_STATIC | MPD_CONST_DATA, 0, 1, 1, 1, dq};
        q.exp = y == MPD_SSIZE_MIN ? MPD_SSIZE_MAX : -y;
        Result r;
        std::uint32_t status = 0;
        mpd_qquantize(r.get(), x.get(), &q, &ctx, &status);
        return {status_value(status), r.value()};
    }
    case TO_INT: {                               // dec_as_long after its test for a special value
        arity(a, 2);
        mpd_context_t ctx = context_of(a, 0);
        Operand x(a, 1);
        Temp t;
        std::uint32_t status = 0;
        mpd_qround_to_int(t.get(), x.get(), &ctx, &status);
        if (status & (MPD_Malloc_error | MPD_Errors)) return {status_value(status), Value::none()};
        return {status_value(status), Value::of(int_of(t.get()))};
    }
    case COEFFICIENT: {
        arity(a, 1);
        Operand x(a, 0);
        Temp t;
        std::uint32_t status = 0;
        if (!mpd_qcopy(t.get(), x.get(), &status)) throw NoMemory{};
        t.get()->exp = 0;
        return {Value::of(int_of(t.get()))};
    }
    case COEFF_DIGITS: {                         // _decimal_Decimal_as_tuple_impl's coefficient
        arity(a, 1);
        Operand x(a, 0);
        Temp t(mpd_qncopy(x.get()));
        if (t.get()->len == 0) return {Value::none()};
        t.get()->exp = 0;
        mpd_clear_flags(t.get());
        char* s = mpd_to_sci(t.get(), 1);
        if (s == nullptr) throw NoMemory{};
        std::string out(s);
        mpd_free(s);
        return {Value::text(std::move(out))};
    }
    case TO_SCI:
    case TO_ENG: {
        arity(a, 2);
        Operand x(a, 0);
        char* s = nullptr;
        int caps = static_cast<int>(small_arg(a, 1));
        mpd_ssize_t size = op == TO_SCI ? mpd_to_sci_size(&s, x.get(), caps) : mpd_to_eng_size(&s, x.get(), caps);
        return {text_of(s, size)};
    }
    case FORMAT:
        if (a.size() != 9) throw Misuse("_decimal primitive: FORMAT takes 9 arguments");
        return format(a);
    case HASH: {
        arity(a, 1);
        Operand x(a, 0);
        return {Value::of(hash_of(x.get()))};
    }
    case VERSION:
        arity(a, 0);
        return {Value::text(mpd_version())};
    default:
        throw Misuse("_decimal primitive: no operation " + std::to_string(op));
    }
}

}  // namespace deccore
