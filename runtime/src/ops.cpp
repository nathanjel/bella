// runtime/src/ops.cpp -- operators, truth, str() and repr(), attributes, items, iteration and
// unpacking on the C++ types (bella/runtime.hpp). User classes' special methods come with step 3a.2.
#include "bella/runtime.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <cstdio>
#include <tuple>

namespace bella {
std::optional<Ref> optional_instance_field(Obj self, const Str* name);   // types.cpp: built-in getsets with an empty field
[[noreturn]] void raise_index_error(const char* what);   // core.cpp: index_in's message and throw in one frame
bool ordered_double(CmpOp op, double a, double b);   // runtime/src/float.cpp: two doubles compared
void refuse_own_hash_name(Obj v);                // runtime/src/call.cpp: a str subclass's name whose hash or equality is its own
void refuse_name_beside_own_key(Obj obj, Obj name);   // the same file: one the object's __dict__ has a key of a program's class for (RL-1253)

// an int's value when it is an immediate's size: an immediate, a bool, or an int subclass's instance
// holding one. A big int answers false here, and is_int true: a path that takes every int asks is_int.
bool as_int(Obj v, std::int64_t& out) {
    if (v.is_small()) {
        out = v.small_value();
        return true;
    }
    if (is_kind(v, Kind::Bool)) {
        out = static_cast<BoolObject*>(v.object())->value ? 1 : 0;
        return true;
    }
    if (is_kind(v, Kind::IntInstance)) {
        auto* i = static_cast<IntInstance*>(v.object());
        if (!i->limbs.empty()) return false;
        out = i->value;
        return true;
    }
    return false;
}
std::string address_text(Obj v) {
    char buf[24];
    std::snprintf(buf, sizeof buf, "0x%llx", static_cast<unsigned long long>(id_bits(v)));
    return buf;
}
namespace {
// an int whose type is the runtime's (an immediate or a bool): what may skip the dispatch
bool as_exact_int(Obj v, std::int64_t& out) { return !is_kind(v, Kind::IntInstance) && as_int(v, out); }

[[noreturn]] void unsupported(const char* sym, Obj a, Obj b) {
    raise_new("TypeError", std::string("unsupported operand type(s) for ") + sym + ": '" + name_cut(type_of(a)->name, 100) + "' and '" +
                               name_cut(type_of(b)->name, 100) + "'");
}

const char* symbol(BinOp op) {
    switch (op) {
        case BinOp::Add: return "+";
        case BinOp::Sub: return "-";
        case BinOp::Mul: return "*";
        case BinOp::TrueDiv: return "/";
        case BinOp::FloorDiv: return "//";
        case BinOp::Mod: return "%";
        case BinOp::Pow: return "** or pow()";
        case BinOp::LShift: return "<<";
        case BinOp::RShift: return ">>";
        case BinOp::And: return "&";
        case BinOp::Or: return "|";
        case BinOp::Xor: return "^";
        case BinOp::MatMul: return "@";
    }
    return "?";
}

// int.hpp holds the immediates' semantics, differentially tested against CPython (make int-test); its
// C++ errors become the Python exceptions they stand for. A result it cannot hold, and a negative
// power, are bigint.cpp's.
Ref int_binary(BinOp op, std::int64_t a, std::int64_t b, bool both_bool) {
    Int x = Int::from_small(a), y = Int::from_small(b), r;
    bool fits = true;
    try {
        switch (op) {
            case BinOp::Add: fits = try_add(x, y, r); break;
            case BinOp::Sub: fits = try_sub(x, y, r); break;
            case BinOp::Mul: fits = try_mul(x, y, r); break;
            case BinOp::FloorDiv: fits = try_floordiv(x, y, r); break;
            case BinOp::Mod: r = int_mod(x, y); break;
            case BinOp::Pow: fits = b >= 0 && try_pow(x, y, r); break;
            case BinOp::LShift: fits = try_lshift(x, y, r); break;
            case BinOp::RShift: r = int_rshift(x, y); break;
            case BinOp::And:
                if (both_bool) return Ref::steal(boolean((a & b) != 0));
                r = int_and(x, y);
                break;
            case BinOp::Or:
                if (both_bool) return Ref::steal(boolean((a | b) != 0));
                r = int_or(x, y);
                break;
            case BinOp::Xor:
                if (both_bool) return Ref::steal(boolean((a ^ b) != 0));
                r = int_xor(x, y);
                break;
            case BinOp::TrueDiv:
                return int_true_divide(int_from_i64(a).get(), int_from_i64(b).get());
            case BinOp::MatMul:
                raise_new("TypeError", std::string("unsupported operand type(s) for ") + symbol(op) + ": 'int' and 'int'");
        }
    } catch (const bella::ZeroDivisionError& e) {
        raise_new("ZeroDivisionError", e.what());
    } catch (const bella::ValueError& e) {
        raise_new("ValueError", e.what());
    }
    if (fits) return Ref::steal(Obj::small(r.small()));
    return big_binary(op, Obj::small(a), Obj::small(b));
}

Ref concat_str(Obj a, Obj b) {                   // PyUnicode_Concat: with an empty one, PyUnicode_FromObject of the other
    const Str* sa = as_str(a);
    const Str* sb = as_str(b);
    if (sb->text.empty()) return is_exact_str(a) ? Ref::share(a) : str_new(sa->text);
    if (sa->text.empty()) return is_exact_str(b) ? Ref::share(b) : str_new(sb->text);
    // both non-empty: at least two code points, so never one of the one-character singletons; two ASCII texts give an ASCII
    // one, written into the new str itself, whose index needs no scan; any other text is made once and taken over
    if (sa->ascii && sb->ascii) return own(new Str(Str::AsciiText{}, sa->text, sb->text));
    std::string text;
    text.reserve(sa->text.size() + sb->text.size());
    text += sa->text;
    text += sb->text;
    return str_take(std::move(text));
}
}  // namespace

// The C++ types' own binary operations: NotImplemented when the operands are not theirs.
// The C++ types' number slots (nb_add, nb_or, ...): NotImplemented for operands they do not know.
// Concatenation and repetition are sequence slots, tried after both operands' number slots
// declined (sequence_op below), as PyNumber_Add and PyNumber_Multiply do.
bool set_like_view(Obj v);
namespace { bool set_like_operator(BinOp op); }
Ref native_binary(BinOp op, Obj a, Obj b) {
    std::int64_t x, y;
    if (op == BinOp::MatMul) return Ref::steal(Obj::of(NOTIMPLEMENTED));   // no built-in type has nb_matrix_multiply
    if (as_int(a, x) && as_int(b, y)) return int_binary(op, x, y, is_kind(a, Kind::Bool) && is_kind(b, Kind::Bool));
    if (is_int(a) && is_int(b)) return big_binary(op, a, b);
    if (op == BinOp::Mod && as_str(a) != nullptr) return str_mod(a, b);   // unicode_mod, whatever b is
    if (op == BinOp::Mod && is_bytes_like(a)) return bytes_format(a, b, is_kind(a, Kind::ByteArray));   // bytes_mod, bytearray_mod
    // mappingproxy_or, on either side: each proxy stands for its mapping and the two are or-ed as any two objects are, so it
    // answers or raises and never declines (the other operand's own slot has declined a proxy before this one is asked)
    if (op == BinOp::Or && (is_kind(a, Kind::Proxy) || is_kind(b, Kind::Proxy))) return binary(BinOp::Or, proxy_stands_for(a), proxy_stands_for(b));
    if (op == BinOp::Or && (is_kind(a, Kind::Class) || is_kind(b, Kind::Class))) return type_or(a, b);   // type_or, on either side
    if (exact_datetime(a) || exact_datetime(b)) return datetime_binary(op, a, b);   // _datetime's slots of exact objects (B3, RL-1189)
    if (is_complex(a) || is_complex(b)) return complex_binary(op, a, b);
    if (is_float(a) || is_float(b)) return float_binary(op, a, b);
    if (is_kind(a, Kind::Set) && is_kind(b, Kind::Set)) return set_binary(op, a, b);
    if ((set_like_view(a) || set_like_view(b)) && set_like_operator(op)) return dictview_binary(op, a, b);   // dictviews_as_number: the view's own slot, on either side
    if (op == BinOp::Or && is_kind(a, Kind::Dict) && is_kind(b, Kind::Dict)) {   // frozendict_or, _PyDict_Or: a copy, updated
        if (is_exact_frozendict(a)) {
            if (static_cast<Dict*>(a.object())->used == 0 && is_exact_frozendict(b)) return Ref::share(b);
            if (!is_subclass_instance(b) && static_cast<Dict*>(b.object())->used == 0) return Ref::share(a);
        }
        Ref out = is_frozendict(a) ? frozendict_copy(a) : dict_copy(static_cast<Dict*>(a.object()));
        dict_update_arg(out.get(), b);
        return out;
    }
    return Ref::steal(Obj::of(NOTIMPLEMENTED));
}

namespace {
const char* const BIN_NAMES[][3] = {
    {"__add__", "__radd__", "__iadd__"}, {"__sub__", "__rsub__", "__isub__"}, {"__mul__", "__rmul__", "__imul__"},
    {"__truediv__", "__rtruediv__", "__itruediv__"}, {"__floordiv__", "__rfloordiv__", "__ifloordiv__"},
    {"__mod__", "__rmod__", "__imod__"}, {"__pow__", "__rpow__", "__ipow__"}, {"__lshift__", "__rlshift__", "__ilshift__"},
    {"__rshift__", "__rrshift__", "__irshift__"}, {"__and__", "__rand__", "__iand__"}, {"__or__", "__ror__", "__ior__"},
    {"__xor__", "__rxor__", "__ixor__"}, {"__matmul__", "__rmatmul__", "__imatmul__"}};
}  // namespace
const char* binop_dunder(BinOp op, bool reflected) { return BIN_NAMES[static_cast<int>(op)][reflected ? 1 : 0]; }
namespace {
// The same names interned, once (D1 of docs/phase2-work-list.md: an operator's sequence step interned its name at each call).
// A call costs some fifteen instructions: its callers ask only for an operand that is an object (sequence_slot_of's first test)
const Str* bin_name(BinOp op, int which) {
    static const auto table = [] {
        std::array<std::array<const Str*, 3>, std::size(BIN_NAMES)> t{};
        for (std::size_t i = 0; i < t.size(); ++i)
            for (std::size_t j = 0; j < 3; ++j) t[i][j] = intern(BIN_NAMES[i][j]);
        return t;
    }();
    return table[static_cast<std::size_t>(op)][static_cast<std::size_t>(which)];
}
}  // namespace
namespace {
// an object whose type is a class of the program's: an instance, or a class whose metaclass is one
bool is_heap_obj(Obj v) { return (v.is_object() && v.object()->kind == Kind::Instance) || has_python_type(v); }
// a subclass instance of a built-in whose class overrides this special method (decision 2026-11-03)
[[gnu::always_inline]] inline bool overridden(Obj v, const char* name) { return is_subclass_instance(v) && overrides_builtin(v, name); }
// what PyIndex_Check asks of an object that is not an int: nb_index, which a class that defines __index__ has, a built-in's
// subclass included
bool has_index_method(Obj v) {
    return (is_heap_obj(v) || is_subclass_instance(v)) && !type_lookup(type_of(v), BELLA_NAME("__index__")).is_unset();
}
bool not_implemented(const Ref& r) { return r.get() == Obj::of(NOTIMPLEMENTED); }

// a method a C type has as a sequence slot, where the C has no number slot: the first class to name it says
bool sequence_slot_of(Obj v, const Str* name) {
    if (!v.is_object()) return false;
    for (ClassObject* c : type_of(v)->mro)
        if (c->attrs.contains(name)) return c->sequence_slots;
    return false;
}

bool repeatable(Obj v);
// A built-in sequence's dunders for + and * are its sequence slots' wrappers (sq_concat, sq_repeat), which update_one_slot
// cannot take for a subclass's number slot: a subclass has nb_add (nb_multiply) only when a class of its own defines
// __add__ or __radd__ (__mul__ or __rmul__), and that slot calls the method by name, the built-in's wrapper included
bool generic_number_slot(Obj self, BinOp op) {
    return overridden(self, BIN_NAMES[static_cast<int>(op)][0]) || overridden(self, BIN_NAMES[static_cast<int>(op)][1]);
}

// one operand's method: a class's dunder (absent: *has false), or the C++ type's operation
Ref operand_method(Obj self, Obj other, BinOp op, bool reflected, bool& has) {
    if ((op == BinOp::Add || op == BinOp::Mul) && self.is_object() && sequence_slot_of(self, bin_name(op, reflected ? 1 : 0))) {
        has = false;
        return Ref{};
    }
    if ((op == BinOp::Add || op == BinOp::Mul) && repeatable(self) && is_subclass_instance(self)) {
        if (!generic_number_slot(self, op)) {    // list's own: no number slot, the sequence step answers
            has = false;
            return Ref{};
        }
        return call_special(self, BIN_NAMES[static_cast<int>(op)][reflected ? 1 : 0], {other}, &has);
    }
    if (is_heap_obj(self) || overridden(self, BIN_NAMES[static_cast<int>(op)][reflected ? 1 : 0])) {
        Ref r = call_special(self, BIN_NAMES[static_cast<int>(op)][reflected ? 1 : 0], {other}, &has);
        return r;
    }
    has = true;
    if (is_subclass_instance(self) && datetime_kind(self.object()->kind)) return datetime_operand_slot(op, self, other, reflected);   // RL-1189
    if (is_int(self) && is_float(other)) return Ref::steal(Obj::of(NOTIMPLEMENTED));   // an int's slots know ints; the float answers from its side
    if ((is_int(self) || is_float(self)) && is_complex(other)) return Ref::steal(Obj::of(NOTIMPLEMENTED));   // and a complex from its own
    if (op == BinOp::Or && is_kind(other, Kind::Class) && !is_kind(self, Kind::Class)) return Ref::steal(Obj::of(NOTIMPLEMENTED));   // type_or is a class's slot
    return reflected ? native_binary(op, other, self) : native_binary(op, self, other);
}
}  // namespace

// binary_op1: the left operand's method, unless the right operand's type is a subclass that
// overrides the reflected method, which then goes first; the reflected method last
bool set_like_view(Obj v) { return is_kind(v, Kind::DictView) && static_cast<DictView*>(v.object())->which != DictView::Values; }

bool is_prelude_class(const ClassObject* c);   // a class the prelude writes for one CPython has in C (call.cpp)
namespace {
bool repeatable(Obj v) { return as_str(v) != nullptr || is_kind(v, Kind::List) || is_kind(v, Kind::Tuple) || is_bytes_like(v); }
// a type with tp_as_sequence, which PyObject_SetItem, PyObject_DelItem and PyNumber_InPlaceMultiply ask: every class of the
// program's (a heap type has one), and of CPython's types those the names table lists under sequence: by their tp_name (its heap
// types, deque, re.Pattern, partial and the like, and the static ones with one, tuple, str, set, range, dict and its views,
// mappingproxy, a struct sequence; not int, float, a function or an iterator; RL-1262)
bool has_sequence_methods(Obj v) {
    const ClassObject* c = type_of(v);
    if (c->heap_type && !is_prelude_class(c)) return true;
    if (cpython_type_number("flags", c)) return cpython_has("sequence", c->name);
    return repeatable(v) || is_kind(v, Kind::Dict) || is_kind(v, Kind::Set) || is_kind(v, Kind::Range) || is_kind(v, Kind::DictView);
}
// Whether `size` items `count` times (count > 0) are more than `most`: by division, since the product may not fit a word
bool repeats_past(std::size_t size, std::int64_t count, std::size_t most) { return size > most / static_cast<std::size_t>(count); }
// the most items a list or a tuple can be asked for: past it CPython's repeat (the product past PY_SSIZE_T_MAX) or its
// allocation (the pointers' bytes past it) says MemoryError before anything is allocated
constexpr std::size_t MOST_ITEMS = static_cast<std::size_t>(PTRDIFF_MAX) / sizeof(Obj);
// `times` references to one object, taken at once: what so many increfs come to (a dead object's error with the first)
inline void incref_times(Obj v, std::size_t times) {
    if (times == 0 || !v.is_object()) return;
    Object* o = v.object();
    if (o->flags & IMMORTAL) return;
    incref(o);
    o->refs += static_cast<std::uint32_t>(times - 1);
}
// sequence_repeat: the count through __index__; then str's, tuple's or list's repeat. Each checks its size by division
// before it multiplies, as CPython's do, an empty sequence is done at once whatever the count, and the whole size is
// reserved before an item is copied: an allocation the host cannot give is MemoryError (D-37) with nothing changed
// (review A83, RL-1284: the product of a size and a count near 2**62 had wrapped, and an empty list was walked count times)
Ref repeat(Obj seq, Obj n, bool in_place) {
    if (!is_int(n) && !has_index_method(n))
        raise_new("TypeError", "can't multiply sequence by non-int of type '" + name_cut(type_of(n)->name, 200) + "'");
    std::int64_t count = index_value(n);
    if (is_bytes_like(seq)) return bytes_repeat(seq, count, in_place);
    if (const Str* s = as_str(seq)) {                // unicode_repeat
        if (count <= 0) return str_new("");
        if (count == 1) return is_exact_str(seq) ? Ref::share(seq) : str_new(s->text);   // unicode_result_unchanged
        if (s->text.empty()) return str_new("");
        if (repeats_past(s->length, count, PTRDIFF_MAX)) raise_new("OverflowError", "repeated string is too long");   // its characters
        if (repeats_past(s->text.size(), count, PTRDIFF_MAX)) raise_no_memory();          // PyUnicode_New: what they take
        std::size_t total = s->text.size() * static_cast<std::size_t>(count);
        std::string out;
        out.reserve(total);                          // MemoryError where the host has no such memory, as PyUnicode_New's
        if (total > (std::size_t{1} << 32)) throw NotImplemented("a str of more than 2**32 bytes");   // and where it has
        for (std::int64_t i = 0; i < count; ++i) out += s->text;
        return str_new(out);
    }
    if (is_kind(seq, Kind::Tuple)) {                // tuple_repeat: an exact tuple itself when empty or once
        auto& items = static_cast<Tuple*>(seq.object())->items;
        if ((items.empty() || count == 1) && is_exact_tuple(seq)) return Ref::share(seq);
        if (items.empty() || count <= 0) return tuple_steal({});
        if (repeats_past(items.size(), count, MOST_ITEMS)) raise_no_memory();
        std::vector<Obj> out;
        out.reserve(items.size() * static_cast<std::size_t>(count));                     // tuple_alloc: the whole size at once
        for (Obj v : items) incref_times(v, static_cast<std::size_t>(count));          // each item's references, then the copies
        for (std::int64_t i = 0; i < count; ++i) out.insert(out.end(), items.begin(), items.end());
        return tuple_steal(std::move(out));
    }
    auto& items = static_cast<List*>(seq.object())->items;
    if (in_place) {                                  // list_inplace_repeat
        if (items.empty() || count == 1) return Ref::share(seq);
        if (count < 1) {
            std::vector<Obj> old = std::move(items);
            items.clear();
            for (auto it = old.rbegin(); it != old.rend(); ++it) decref(*it);
            return Ref::share(seq);
        }
        if (repeats_past(items.size(), count, MOST_ITEMS)) raise_no_memory();
        std::size_t once = items.size();
        items.reserve(once * static_cast<std::size_t>(count));                           // list_resize: the list as it was where it fails
        for (std::size_t k = 0; k < once; ++k) incref_times(items[k], static_cast<std::size_t>(count) - 1);
        items.resize(once * static_cast<std::size_t>(count));                            // within what was reserved
        for (std::int64_t i = 1; i < count; ++i) std::copy_n(items.data(), once, items.data() + static_cast<std::size_t>(i) * once);
        return Ref::share(seq);
    }
    auto* l = new List;
    Ref r = own(l);
    if (items.empty() || count <= 0) return r;       // list_repeat: an empty list at once
    if (repeats_past(items.size(), count, MOST_ITEMS)) raise_no_memory();
    l->items.reserve(items.size() * static_cast<std::size_t>(count));                    // list_new_prealloc: the whole size at once
    for (Obj v : items) incref_times(v, static_cast<std::size_t>(count));              // each item's references, then the copies
    if (items.size() == 1) l->items.assign(static_cast<std::size_t>(count), items[0]);  // `[x] * n`: one fill
    else for (std::int64_t i = 0; i < count; ++i) l->items.insert(l->items.end(), items.begin(), items.end());
    return r;
}
// A built-in sequence's slots, which a subclass keeps while no class of its own defines the method: update_one_slot finds a
// function where it wanted the wrapper, and these slots have no generic form (sq_repeat is both __mul__'s and __rmul__'s)
bool keeps_concat(Obj v) { return repeatable(v) && !overridden(v, "__add__"); }
bool keeps_inplace_concat(Obj v) { return (is_kind(v, Kind::List) || is_kind(v, Kind::ByteArray)) && !overridden(v, "__iadd__"); }
bool keeps_repeat(Obj v) { return repeatable(v) && !overridden(v, "__mul__") && !overridden(v, "__rmul__"); }
bool keeps_inplace_repeat(Obj v) { return (is_kind(v, Kind::List) || is_kind(v, Kind::ByteArray)) && !overridden(v, "__imul__"); }

// sq_concat and sq_inplace_concat of bytes, bytearray, list, tuple and str: what the slot does with the other operand
Ref builtin_concat(Obj a, Obj b, bool in_place) {
    if (is_bytes_like(a)) {
        if (in_place && is_kind(a, Kind::ByteArray)) {
            bytes_iadd(a, b);
            return Ref::share(a);
        }
        return bytes_concat(a, b);
    }
    if (is_kind(a, Kind::List)) {
        if (in_place) {
            list_extend(a, b);
            return Ref::share(a);
        }
        if (!is_kind(b, Kind::List))
            raise_new("TypeError", "can only concatenate list (not \"" + name_cut(type_of(b)->name, 200) + "\") to list");
        auto* l = new List;
        Ref r = own(l);
        const auto& left = static_cast<List*>(a.object())->items;
        const auto& right = static_cast<List*>(b.object())->items;
        l->items.reserve(left.size() + right.size());
        for (Obj v : left) { incref(v); l->items.push_back(v); }
        for (Obj v : right) { incref(v); l->items.push_back(v); }
        return r;
    }
    if (is_kind(a, Kind::Tuple)) {
        if (static_cast<Tuple*>(a.object())->items.empty() && is_exact_tuple(b)) return Ref::share(b);
        if (!is_kind(b, Kind::Tuple))
            raise_new("TypeError", "can only concatenate tuple (not \"" + name_cut(type_of(b)->name, 200) + "\") to tuple");
        if (static_cast<Tuple*>(b.object())->items.empty() && is_exact_tuple(a)) return Ref::share(a);
        std::vector<Obj> items;
        const auto& left = static_cast<Tuple*>(a.object())->items;
        const auto& right = static_cast<Tuple*>(b.object())->items;
        items.reserve(left.size() + right.size());
        for (Obj v : left) { incref(v); items.push_back(v); }
        for (Obj v : right) { incref(v); items.push_back(v); }
        return tuple_steal(std::move(items));
    }
    if (as_str(a) != nullptr) {
        const Str* sb = as_str(b);
        if (sb == nullptr) raise_new("TypeError", "can only concatenate str (not \"" + name_cut(type_of(b)->name, 200) + "\") to str");
        return concat_str(a, b);
    }
    return Ref::steal(Obj::of(NOTIMPLEMENTED));
}

// PyNumber_Add's and PyNumber_Multiply's sequence step, once both number slots declined: the left operand's concatenation
// (sq_inplace_concat first for +=), or repetition by the first operand that has sq_repeat (for *=, sq_inplace_repeat first,
// and the right operand only when the left has no sequence methods at all)
Ref sequence_op(BinOp op, Obj a, Obj b, bool in_place) {
    if (op == BinOp::Add && sequence_slot_of(a, in_place ? BELLA_NAME("__iadd__") : BELLA_NAME("__add__"))) return call_special(a, in_place ? "__iadd__" : "__add__", {b});
    if (op == BinOp::Mul) {                          // sequence_repeat, on the first operand with a slot
        const char* name = in_place ? "__imul__" : "__mul__";
        Obj seq = sequence_slot_of(a, in_place ? BELLA_NAME("__imul__") : BELLA_NAME("__mul__")) ? a : !repeatable(a) && sequence_slot_of(b, BELLA_NAME("__mul__")) ? b : Obj{};
        if (!seq.is_unset()) {
            Obj n = seq == a ? b : a;
            if (type_lookup(type_of(n), BELLA_NAME("__index__")).is_unset())
                raise_new("TypeError", "can't multiply sequence by non-int of type '" + name_cut(type_of(n)->name, 200) + "'");
            return call_special(seq, seq == a ? name : "__mul__", {n});
        }
    }
    if (op == BinOp::Add) {
        bool inplace_slot = in_place && keeps_inplace_concat(a);
        if (inplace_slot || keeps_concat(a)) return builtin_concat(a, b, inplace_slot);
    }
    if (op == BinOp::Mul) {
        bool inplace_slot = in_place && keeps_inplace_repeat(a);
        if (inplace_slot || keeps_repeat(a)) return repeat(a, b, inplace_slot);
        if ((!in_place || !has_sequence_methods(a)) && keeps_repeat(b)) return repeat(b, a, false);
    }
    return Ref::steal(Obj::of(NOTIMPLEMENTED));
}
bool set_like_operator(BinOp op) { return op == BinOp::And || op == BinOp::Or || op == BinOp::Sub || op == BinOp::Xor; }
}  // namespace

// list.__add__ and the others: sq_concat and sq_repeat (wrap_binaryfunc, wrap_indexargfunc), which
// raise for an operand they cannot take; only the `+` and `*` operators try its reflected method
Ref sequence_concat(Obj self, Obj other) { return builtin_concat(self, other, false); }
Ref sequence_repeat(Obj self, Obj count) { return repeat(self, int_from_i64(index_value(count)).get(), false); }
Ref sequence_inplace_concat(Obj self, Obj other) { return builtin_concat(self, other, true); }
Ref sequence_inplace_repeat(Obj self, Obj count) { return repeat(self, int_from_i64(index_value(count)).get(), true); }

// PySequence_Check: a class's __getitem__ gives it sq_item; a mapping's mp_subscript does not
static bool sequence_check(Obj v) {
    if (is_kind(v, Kind::Dict)) {
        // PyDict_Check refuses a dict and every class over it. A frozendict is no dict: the type itself has no sq_item, and a
        // class statement's class over it has one (its __getitem__ is a method descriptor, for which update_one_slot puts
        // the generic slot there), so its __add__ and __mul__ are asked (review A38, RL-864)
        ClassObject* t = type_of(v);
        return is_frozendict(v) && t->heap_type && !c_type(t);
    }
    if (is_kind(v, Kind::Proxy)) return false;
    if (v.is_object() && v.object()->cls->weak_proxy) return false;
    return has_sq_item(v);
}
bool is_sequence(Obj v) { return sequence_check(v); }   // PySequence_Check
Ref i_tp_name(Obj, Args a) {                      // a class's tp_name: its module's name in it, for a C type that has one
    positional_only(a, "_tp_name", 1, 2);
    const auto& name = type_of(a.pos(0))->name;
    if (a.npos == 2) return str_new(name_cut(name, index_value(a.pos(1))));
    return str_new(name);
}
Ref i_sequence_check(Obj, Args a) {
    positional_only(a, "_sequence_check", 1, 1);
    return Ref::steal(boolean(sequence_check(a.pos(0))));
}
// PySequence_Size: the type's sq_length, which a mapping's length is not. A class of the program's that has a __len__ has the
// slot; of CPython's own types a dict, a frozendict, a mappingproxy and a Context have a mapping's length alone, and so has a
// class that takes its __len__ from one of them (review A36, RL-814, RL-820)
Ref i_sequence_size(Obj, Args a) {
    positional_only(a, "_sequence_size", 1, 1);
    Obj v = a.pos(0);
    ClassObject* t = type_of(v);
    static const Str* const name = intern("__len__");
    // a class statement's class has sq_length wherever its MRO has a __len__, a dict's too: update_one_slot fills the slot from
    // the wrapper it finds. Only CPython's own types can have a mapping's length alone (review A37, RL-843)
    bool statement = t->heap_type && !c_type(t);
    for (ClassObject* c : t->mro) {
        if (!c->attrs.contains(name)) continue;
        bool of_cpython = !c->heap_type || c_type(c);
        if (!statement && of_cpython && (c == types().dict || c == types().frozendict || c == types().mappingproxy || c->name == "_contextvars.Context"))
            raise_new("TypeError", name_cut(t->name, 200) + " is not a sequence");
        return invoke(builtin("len").get(), {v});
    }
    raise_new("TypeError", "object of type '" + name_cut(t->name, 200) + "' has no len()");
}
Ref binary_op1(BinOp op, Obj a, Obj b);
// PySequence_Repeat(o, count): the type's sq_repeat; else, for what appears to be a sequence, its number slot for *; else
// "can't be repeated". An object with __mul__ and no sequence slots is not asked (review A37, RL-856)
Ref i_sequence_repeat(Obj, Args a) {
    positional_only(a, "_sequence_repeat", 2, 2);
    Obj o = a.pos(0), count = a.pos(1);
    if (keeps_repeat(o)) return repeat(o, count, false);
    if (sequence_check(o)) {
        Ref r = binary_op1(BinOp::Mul, o, count);
        if (!not_implemented(r)) return r;
    }
    raise_new("TypeError", "'" + name_cut(type_of(o)->name, 200) + "' object can't be repeated");
}
// PySequence_Concat(s, o) and PySequence_InPlaceConcat: a sequence type's own, else nb_add or
// nb_inplace_add if s is a sequence (a class with only __add__), never the reflected sequence path
Ref binary_op1(BinOp op, Obj a, Obj b);
Ref i_sequence_concat(Obj, Args a) {
    positional_only(a, "_sequence_concat", 3, 3);
    Obj s = a.pos(0), o = a.pos(1);
    bool in_place = truth(a.pos(2));
    bool inplace_slot = in_place && keeps_inplace_concat(s);
    if (inplace_slot || keeps_concat(s)) return builtin_concat(s, o, inplace_slot);
    if (sequence_check(s) && sequence_check(o)) {   // both appear to be sequences: BINARY_IOP1 or BINARY_OP1 over nb_add
        if (in_place && (is_heap_obj(s) || overridden(s, "__iadd__"))) {
            bool has = false;
            Ref r = call_special(s, "__iadd__", {o}, &has);
            if (has && !not_implemented(r)) return r;
        }
        Ref r = binary_op1(BinOp::Add, s, o);
        if (!not_implemented(r)) return r;
    }
    raise_new("TypeError", "'" + name_cut(type_of(s)->name, 200) + "' object can't be concatenated");
}

// an exact int that is an immediate, or an exact float: no class of the program's and no method of its own to ask
[[gnu::always_inline]] inline bool plain_number(Obj v) { return v.is_small() || is_kind(v, Kind::Float); }

namespace {
// A class's attribute as `type` gives it, for a name no class of the metaclass's has but as `type` has it: the metaclass
// is `type`, or it reads attributes as `type` does (its own __getattribute__, no __getattr__) and adds nothing under the name
bool reads_as_type(const ClassObject* c, const Str* name) {
    ClassObject* meta = c->cls;
    if (meta == types().type) return true;
    return type_lookup(meta, name) == type_lookup(types().type, name)
        && type_lookup(meta, BELLA_NAME("__getattribute__")) == type_lookup(types().type, BELLA_NAME("__getattribute__"))
        && type_lookup(meta, BELLA_NAME("__getattr__")).is_unset();
}
// The generic slot of an operator (slot_nb_*; update_one_slot): the first class of the type's bases to have the method,
// or the reflected one, is a class of the program's. A built-in's own, and a class the prelude writes for a C type, have
// the C function there
bool generic_slot(const ClassObject* t, const Str* method, const Str* reflected) {
    for (const Str* name : {method, reflected})
        for (const ClassObject* c : t->mro) {
            if (c->heap_type && !is_prelude_class(c)) {
                if (c->attrs.contains(name)) return true;
            } else if (c->attrs.contains(name) || cpython_has(c->name, name->text)) {
                break;
            }
        }
    return false;
}
}  // namespace
// method_is_overloaded (Objects/typeobject.c), which SLOT1BINFULL asks where the left operand's class has the generic
// slot and the right's is its subclass: getattr(type(right), name), getattr(type(left), name), and `!=` of the two
// answers. A function is what its class gives for it and is unequal to every other object, and so is the one method a
// built-in type has under the name; so where each entry is a function, a built-in's own (two of those only when they
// are one object) or absent, and both classes give their attributes as `type` does, the entries are compared as they
// stand and nothing runs. Any other entry is asked for as CPython asks: a classmethod is bound to the class that is
// asked (one entry, two unequal answers), a staticmethod gives its function (two entries, one answer), an object with
// __get__ is called with no instance, a metaclass may answer for the class, and the answers' own __ne__ runs where they
// are not one object (review A81, RL-1281: the entries were compared as they stand whatever they were; C-3-120)
bool reflected_is_overloaded(ClassObject* left, ClassObject* right, const Str* name) {
    Obj rb = type_lookup(right, name), ra = type_lookup(left, name);
    auto function_or_none = [](Obj e) { return e.is_unset() || (e.is_object() && e.object()->kind == Kind::PyFunction); };
    auto runtimes_own = [](Obj e) { return e.is_object() && (e.object()->kind == Kind::Builtin || e.object()->kind == Kind::Function); };
    if ((function_or_none(ra) || runtimes_own(ra)) && (function_or_none(rb) || runtimes_own(rb))
        && !(runtimes_own(ra) && runtimes_own(rb) && ra != rb) && reads_as_type(left, name) && reads_as_type(right, name))
        return !rb.is_unset() && rb != ra;
    Ref b = optional_getattr(Obj::of(right), name);
    if (b.get().is_unset()) return false;            // the right operand's class has none
    Ref a = optional_getattr(Obj::of(left), name);
    if (a.get().is_unset()) return true;             // it has one and the left's has none
    return a.get() != b.get() && truth(compare(CmpOp::Ne, a.get(), b.get()).get());   // PyObject_RichCompareBool(a, b, Py_NE)
}

// binary_op1: the operands' number slots, NotImplemented when both decline
Ref binary_op1(BinOp op, Obj a, Obj b) {
    std::int64_t x, y;
    if (op != BinOp::MatMul && as_exact_int(a, x) && as_exact_int(b, y)) return int_binary(op, x, y, is_kind(a, Kind::Bool) && is_kind(b, Kind::Bool));
    if (plain_number(a) && plain_number(b) && op != BinOp::MatMul) return float_binary(op, a, b);   // one is a float: two ints are done
    if (!is_heap_obj(a) && !is_heap_obj(b) && !is_subclass_instance(a) && !is_subclass_instance(b)) return native_binary(op, a, b);
    ClassObject *ta = type_of(a), *tb = type_of(b);
    const char* rname = BIN_NAMES[static_cast<int>(op)][1];
    bool tried_reflected = false, has = false;
    // a built-in sequence's subclass has a number slot for + or * only when a class of its own defines the pair (operand_method)
    bool sequence_without_slot = (op == BinOp::Add || op == BinOp::Mul) && repeatable(b) && is_subclass_instance(b) && !generic_number_slot(b, op);
    if (ta != tb && (is_heap_obj(b) || is_subclass_instance(b)) && is_subclass(tb, ta) && !sequence_without_slot) {   // a subclass's reflected method first
        const Str* reflected = bin_name(op, 1);
        Obj rb = type_lookup(tb, reflected);
        // method_is_overloaded: the right class's reflected method against the left's, whatever the left derives from
        // (RL-1132), asked of the classes where the left's slot is the generic one (RL-1281); a left operand whose slot
        // is a built-in's, or that has none, is not asked, and the right's reflected method goes first where it has one
        Obj ra = is_heap_obj(a) || is_subclass_instance(a) ? type_lookup(ta, reflected) : Obj{};
        bool asked = (is_heap_obj(a) || is_subclass_instance(a)) && generic_slot(ta, bin_name(op, 0), reflected);
        bool overloaded = asked ? reflected_is_overloaded(ta, tb, reflected) : (!rb.is_unset() && rb != ra);
        if (overloaded) {
            tried_reflected = true;
            if (!rb.is_unset()) {                    // vectorcall_maybe: NotImplemented where the type has no such method
                Ref r = call_special(b, rname, {a});
                if (!not_implemented(r)) return r;
            }
        }
    }
    Ref r = operand_method(a, b, op, false, has);
    if (has && !not_implemented(r)) return r;
    if (ta != tb && !tried_reflected) {
        r = operand_method(b, a, op, true, has);
        if (has && !not_implemented(r)) return r;
    }
    return Ref::steal(Obj::of(NOTIMPLEMENTED));
}

namespace {
Ref binary_impl(BinOp op, Obj a, Obj b);
Ref inplace_impl(BinOp op, Obj a, Obj b);
}  // namespace
Ref binary(BinOp op, Obj a, Obj b) { return no_memory_as_error([&] { return binary_impl(op, a, b); }); }   // RL-1136
Ref inplace(BinOp op, Obj a, Obj b) { return no_memory_as_error([&] { return inplace_impl(op, a, b); }); }
namespace {
Ref binary_impl(BinOp op, Obj a, Obj b) {
    // binary_op1's first case for two immediates. Neither is a bool or a subclass,
    // and int_binary never declines. Matrix multiplication still needs the protocol.
    if (a.is_small() && b.is_small() && op != BinOp::MatMul)
        return int_binary(op, a.small_value(), b.small_value(), false);
    // two exact strs: str has no number slot, and neither operand is a subclass's with a reflected method to ask first, so
    // PyNumber_Add comes to str's sq_concat, PyUnicode_Concat (CPython's BINARY_OP_ADD_UNICODE goes there directly)
    if (op == BinOp::Add && is_exact_str(a) && is_exact_str(b)) return concat_str(a, b);
    Ref r = binary_op1(op, a, b);
    if (!not_implemented(r)) return r;
    r = sequence_op(op, a, b, false);
    if (!not_implemented(r)) return r;
    // a class's own method that declined has answered for that operand; the table speaks of the built-ins
    if (!overridden(a, BIN_NAMES[static_cast<int>(op)][0]) && !overridden(b, BIN_NAMES[static_cast<int>(op)][1]))
        refuse_unimplemented_operator("binop", a, symbol(op), b);
    unsupported(symbol(op), a, b);
}

// PyNumber_InPlace*: the left operand's in-place method, then binary_op1, then the sequence step. A class of the program's
// over list or bytearray has the built-in's in-place concatenation as its nb_inplace_add (update_one_slot: resolve_slotdups
// finds sq_inplace_concat alone under __iadd__, whose wrapper is nb_inplace_add's), so `+=` concatenates before any __add__ of
// the class's is asked; __imul__'s wrapper is not nb_inplace_multiply's, which stays empty, and `*=` asks __mul__ (RL-1133)
Ref inplace_impl(BinOp op, Obj a, Obj b) {
    // two exact strs: str has no __iadd__ and no number slot, so PyNumber_InPlaceAdd comes to PyUnicode_Concat as `+` does
    if (op == BinOp::Add && is_exact_str(a) && is_exact_str(b)) return concat_str(a, b);
    if (plain_number(a) && plain_number(b)) {        // int and float have no in-place slot: PyNumber_InPlace* is binary_op1's
        if (Ref r = binary_op1(op, a, b); !not_implemented(r)) return r;
    }
    const char* iname = BIN_NAMES[static_cast<int>(op)][2];
    bool sequence_inplace = (op == BinOp::Add || op == BinOp::Mul) && a.is_object() && sequence_slot_of(a, bin_name(op, 2));
    if ((is_heap_obj(a) || overridden(a, iname)) && !sequence_inplace) {
        bool has = false;
        Ref r = call_special(a, iname, {b}, &has);
        if (has && !not_implemented(r)) return r;
    } else if (op == BinOp::Add && is_subclass_instance(a) && keeps_inplace_concat(a)) {
        return builtin_concat(a, b, true);           // list_inplace_concat, bytearray_iconcat: the subclass's nb_inplace_add
    }
    // a set's or a dict's own in-place operation is its in-place slot: one the class overrode and that declined is not
    // asked again, binary_op1 answers with a new object of the base type (RL-1134)
    if (is_kind(a, Kind::Set) && set_like_operator(op) && !overridden(a, iname)) {
        Ref r = set_inplace(op, a, b);
        if (!not_implemented(r)) return r;
    }
    if (op == BinOp::Or && is_dict(a) && !overridden(a, iname)) {   // dict_ior: any mapping or pairs
        dict_update_arg(a, b);
        return Ref::share(a);
    }
    if (op == BinOp::Or && is_kind(a, Kind::Proxy))    // mappingproxy_ior
        raise_new("TypeError", "'|=' is not supported by mappingproxy; use '|' instead");
    Ref r = binary_op1(op, a, b);
    if (!not_implemented(r)) return r;
    r = sequence_op(op, a, b, true);
    if (!not_implemented(r)) return r;
    std::string sym = op == BinOp::Pow ? "**=" : std::string(symbol(op)) + "=";
    // a class's own method that declined has answered for that operand, as in binary(); the table speaks of the built-ins
    const char* const* names = BIN_NAMES[static_cast<int>(op)];
    // and a heap subclass's own sequence methods, empty, keep the right operand's repetition away (PyNumber_InPlaceMultiply
    // tries the right operand only when the left has none), where the built-in it derives from has none
    bool own_sequence_methods = op == BinOp::Mul && is_subclass_instance(a) && !repeatable(a) && keeps_repeat(b);
    if (!overridden(a, names[2]) && !overridden(a, names[0]) && !overridden(b, names[1]) && !own_sequence_methods)
        refuse_unimplemented_operator("iop", a, sym, b);
    unsupported(sym.c_str(), a, b);
}
}  // namespace

namespace {
Ref unary_special(Obj a, const char* dunder, const char* sym) {
    bool has = false;
    if (is_heap_obj(a) || is_subclass_instance(a) || (a.is_object() && datetime_kind(a.object()->kind))) {   // _datetime's nb_* (B3)
        Ref r = call_special(a, dunder, {}, &has);
        if (has) return r;
    }
    raise_new("TypeError", std::string("bad operand type for unary ") + sym + ": '" + name_cut(type_of(a)->name, 200) + "'");
}
}  // namespace

Ref unary_neg(Obj a) {
    std::int64_t x;
    if (is_float(a) && !overridden(a, "__neg__")) return float_ref(-float_value(a));
    if (is_complex(a) && !overridden(a, "__neg__")) return complex_ref(-static_cast<Complex*>(a.object())->real, -static_cast<Complex*>(a.object())->imag);
    if (as_int(a, x) && !overridden(a, "__neg__")) return int_from_i64(-x);
    if (is_int(a) && !overridden(a, "__neg__")) return big_negate(a);
    return unary_special(a, "__neg__", "-");
}
Ref unary_pos(Obj a) {
    std::int64_t x;
    if (is_float(a) && !overridden(a, "__pos__")) return is_kind(a, Kind::Float) ? Ref::share(a) : float_ref(float_value(a));   // float_float
    if (is_complex(a) && !overridden(a, "__pos__"))    // complex_pos
        return is_kind(a, Kind::Complex) ? Ref::share(a) : complex_ref(static_cast<Complex*>(a.object())->real, static_cast<Complex*>(a.object())->imag);
    if (as_int(a, x) && !overridden(a, "__pos__")) return int_from_i64(x);
    if (is_int(a) && !overridden(a, "__pos__")) return big_plain(a);
    return unary_special(a, "__pos__", "+");
}
Ref unary_invert(Obj a) {
    std::int64_t x;
    if (is_kind(a, Kind::Bool)) {                // bool_invert: its warning (an error under a filter that makes it one), then the int's
        warn_ex("DeprecationWarning",
                "Bitwise inversion '~' on bool is deprecated and will be removed in Python 3.16. This returns the bitwise inversion of the "
                "underlying int object and is usually not what you expect from negating a bool. Use the 'not' operator for boolean "
                "negation or ~int(x) if you really want the bitwise inversion of the underlying int.");
        return int_from_i64(static_cast<BoolObject*>(a.object())->value ? -2 : -1);
    }
    if (as_int(a, x) && !overridden(a, "__invert__")) return int_from_i64(~x);
    if (is_int(a) && !overridden(a, "__invert__")) return big_invert(a);
    return unary_special(a, "__invert__", "~");
}

// ---- comparison ----
namespace {
const char* symbol(CmpOp op) {
    switch (op) {
        case CmpOp::Lt: return "<";
        case CmpOp::Le: return "<=";
        case CmpOp::Eq: return "==";
        case CmpOp::Ne: return "!=";
        case CmpOp::Gt: return ">";
        case CmpOp::Ge: return ">=";
        default: return "?";
    }
}
template <class T>
bool ordered(CmpOp op, const T& a, const T& b) {
    switch (op) {
        case CmpOp::Lt: return a < b;
        case CmpOp::Le: return a <= b;
        case CmpOp::Eq: return a == b;
        case CmpOp::Ne: return a != b;
        case CmpOp::Gt: return a > b;
        case CmpOp::Ge: return a >= b;
        default: return false;
    }
}
bool tuple_items_contain(Obj container, Obj item) {   // tuple_contains: the items, whatever a subclass says
    for (Obj v : static_cast<Tuple*>(container.object())->items)
        if (v == item || truth(compare(CmpOp::Eq, v, item).get())) return true;
    return false;
}
}  // namespace
bool str_contains(Obj self, Obj item) {
    const Str* sub = as_str(item);
    if (sub == nullptr) raise_new("TypeError", "'in <string>' requires string as left operand, not " + name_cut(type_of(item)->name, 100));
    return name_arg(self)->text.find(sub->text) != std::string::npos;
}
namespace {
bool contains(Obj container, Obj item) {
    auto equal = [&](Obj v) { return v == item || truth(compare(CmpOp::Eq, v, item).get()); };
    if (is_exact_str(container)) return str_contains(container, item);   // PyUnicode_Contains: an exact str is none of the kinds below, and has no method of the program's
    if (is_kind(container, Kind::DictView)) {    // dictkeys_contains, dictitems_contains; values by iteration
        auto* view = static_cast<DictView*>(container.object());
        auto* d = static_cast<Dict*>(view->dict.object());
        if (view->which == DictView::Keys) return !dict_get(d, item).is_unset();
        if (view->which == DictView::Items) {
            if (!is_kind(item, Kind::Tuple) || static_cast<Tuple*>(item.object())->items.size() != 2) return false;
            Ref pair = Ref::share(item);
            Obj found = dict_get(d, static_cast<Tuple*>(item.object())->items[0]);
            if (found.is_unset()) return false;
            Ref held = Ref::share(found);
            Obj want = static_cast<Tuple*>(item.object())->items[1];
            return held.get() == want || truth(compare(CmpOp::Eq, held.get(), want).get());
        }
        Ref it = iter(container);
        for (;;) {
            Ref v = for_next(it.get());
            if (is_end(v)) return false;
            if (equal(v.get())) return true;
        }
    }
    if (is_kind(container, Kind::Tuple) && !overridden(container, "__contains__")) return tuple_items_contain(container, item);
    if (is_kind(container, Kind::List) && !overridden(container, "__contains__")) return list_contains(container, item);
    if (is_kind(container, Kind::Dict) && !overridden(container, "__contains__"))
        return !dict_get(static_cast<Dict*>(container.object()), item).is_unset();
    if (is_kind(container, Kind::Dict)) return truth(call_special(container, "__contains__", {item}).get());
    if (is_kind(container, Kind::Set) && !overridden(container, "__contains__")) return set_contains(static_cast<SetObject*>(container.object()), item);
    if (is_bytes_like(container) && !overridden(container, "__contains__")) return bytes_contains(container, item);
    if (as_str(container) != nullptr && !overridden(container, "__contains__")) return str_contains(container, item);
    if (is_kind(container, Kind::Range)) {           // range_contains: arithmetic for an exact int or a bool, else the search
        if (item.is_small() || is_kind(item, Kind::Bool) || is_kind(item, Kind::BigInt)) return range_contains_int(container, item);
        Ref it = iter(container);
        for (Ref v = for_next(it.get()); !is_end(v); v = next_after(v, it.get()))
            if (equal(v.get())) return true;
        return false;
    }
    // PySequence_Contains: the type's __contains__ (slot_sq_contains: None says it is no container,
    // G9 2.8), else _PySequence_IterSearch, whose iter()'s TypeError is reworded; an iterator or a
    // mappingproxy goes this way as an instance does (RL-299)
    if (type_lookup(type_of(container), BELLA_NAME("__contains__")) == None())
        raise_new("TypeError", "'" + name_cut(type_of(container)->name, 200) + "' object is not a container");
    bool has = false;
    Ref r = call_special(container, "__contains__", {item}, &has);
    if (has) return truth(r.get());
    Ref it;
    try {
        it = iter(container);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        raise_new("TypeError", "argument of type '" + name_cut(type_of(container)->name, 200) + "' is not a container or iterable");
    }
    for (Ref v = for_next(it.get()); !is_end(v); v = next_after(v, it.get()))
        if (equal(v.get())) return true;
    return false;
}
// list_richcompare and tuplerichcompare (Objects/listobject.c, tupleobject.c): a list's lengths
// first for == and !=; the first position whose items differ, the items held while user code
// runs and the current lengths read again at every step, since __eq__ may change a list; then
// the lengths, or the ordering of those items, whose result object is returned as it is
// (review 2026-11-03, A9-1, A9-13).
Ref sequence_compare(CmpOp op, Obj v, Obj w, bool lists) {
    auto items = [&](Obj x) -> const std::vector<Obj>& {
        return lists ? static_cast<List*>(x.object())->items : static_cast<Tuple*>(x.object())->items;
    };
    if (lists && items(v).size() != items(w).size() && (op == CmpOp::Eq || op == CmpOp::Ne))
        return Ref::steal(boolean(op == CmpOp::Ne));
    std::size_t i = 0;
    for (; i < items(v).size() && i < items(w).size(); ++i) {
        Ref vi = Ref::share(items(v)[i]), wi = Ref::share(items(w)[i]);
        if (vi.get() == wi.get()) continue;
        Ref eq = compare(CmpOp::Eq, vi.get(), wi.get());
        if (!truth(eq.get())) break;
    }
    std::size_t vn = items(v).size(), wn = items(w).size();
    if (i >= vn || i >= wn) return Ref::steal(boolean(ordered(op, vn, wn)));
    if (op == CmpOp::Eq) return Ref::steal(boolean(false));
    if (op == CmpOp::Ne) return Ref::steal(boolean(true));
    Ref vi = Ref::share(items(v)[i]), wi = Ref::share(items(w)[i]);
    return compare(op, vi.get(), wi.get());
}
}  // namespace

// The C++ types' own comparisons: NotImplemented when the operands are not theirs.
Ref native_compare(CmpOp op, Obj a, Obj b) {
    std::int64_t x, y;
    if (as_int(a, x) && as_int(b, y)) return Ref::steal(boolean(ordered(op, x, y)));
    if (a.is_object() && datetime_kind(a.object()->kind)) return datetime_compare(op, a, b);   // _datetime's tp_richcompare (B3)
    if (is_int(a) && is_int(b)) return Ref::steal(boolean(ordered(op, big_compare(a, b), 0)));
    if (is_float(a)) return float_compare(op, a, b);
    if (is_complex(a)) return complex_compare(op, a, b);
    const Str* sa = as_str(a);
    const Str* sb = as_str(b);
    if (sa != nullptr && sb != nullptr)                // code point order: UTF-8 byte order is code point order
        return Ref::steal(boolean(ordered(op, std::string_view(sa->text), std::string_view(sb->text))));
    if (is_kind(a, Kind::Tuple) && is_kind(b, Kind::Tuple)) return sequence_compare(op, a, b, false);
    if (is_kind(a, Kind::List) && is_kind(b, Kind::List)) return sequence_compare(op, a, b, true);
    if (is_kind(a, Kind::Dict) && is_kind(b, Kind::Dict)) {   // dict_richcompare: == and != only
        if (op != CmpOp::Eq && op != CmpOp::Ne) return Ref::steal(Obj::of(NOTIMPLEMENTED));
        return Ref::steal(boolean(dict_equal(static_cast<Dict*>(a.object()), static_cast<Dict*>(b.object())) == (op == CmpOp::Eq)));
    }
    if (is_kind(a, Kind::Set) && is_kind(b, Kind::Set)) return set_compare(op, a, b);
    // bytes_richcompare takes bytes alone, so a bytearray answers from its side; bytearray_richcompare takes either
    if ((is_kind(a, Kind::ByteArray) && is_bytes_like(b)) || (is_kind(a, Kind::Bytes) && is_kind(b, Kind::Bytes))) return bytes_compare(op, a, b);
    if (is_kind(a, Kind::ByteArray) && is_memoryview(b)) {   // a view: its simple buffer, or NotImplemented (released, strided) (RL-992)
        if (!view_simple_ok(b)) return Ref::steal(Obj::of(NOTIMPLEMENTED));
        Ref other = bytes_new(simple_view(b));
        return bytes_compare(op, a, other.get());
    }
    if (is_kind(a, Kind::Range) && is_kind(b, Kind::Range)) {   // range_richcompare: == and != only
        if (op != CmpOp::Eq && op != CmpOp::Ne) return Ref::steal(Obj::of(NOTIMPLEMENTED));
        return Ref::steal(boolean((a == b || range_equal(a, b)) == (op == CmpOp::Eq)));
    }
    if (is_kind(a, Kind::Method) && is_kind(b, Kind::Method)) {   // method_richcompare: == and != only
        if (op != CmpOp::Eq && op != CmpOp::Ne) return Ref::steal(Obj::of(NOTIMPLEMENTED));
        auto *m0 = static_cast<Method*>(a.object()), *m1 = static_cast<Method*>(b.object());
        Ref same = compare(CmpOp::Eq, m0->func, m1->func);
        bool eq = (m0->func == m1->func || truth(same.get())) && m0->self == m1->self;
        return Ref::steal(boolean(eq == (op == CmpOp::Eq)));
    }
    if (is_kind(a, Kind::Builtin) && is_kind(b, Kind::Builtin) &&
        (a.object()->cls == types().builtin || a.object()->cls == types().builtin_method || a.object()->cls == types().method_wrapper) &&
        (b.object()->cls == types().builtin || b.object()->cls == types().builtin_method || b.object()->cls == types().method_wrapper)) {   // meth_richcompare, wrapper_richcompare: the same function of the same object
        if (op != CmpOp::Eq && op != CmpOp::Ne) return Ref::steal(Obj::of(NOTIMPLEMENTED));
        auto *b0 = static_cast<Builtin*>(a.object()), *b1 = static_cast<Builtin*>(b.object());
        bool eq = b0->fn == b1->fn && b0->written.get() == b1->written.get() && b0->self == b1->self;
        if (b0->cls == types().method_wrapper || b1->cls == types().method_wrapper)   // wrapper_richcompare: the same descriptor, which one C function may serve twice
            eq = eq && b0->cls == b1->cls && b0->owner == b1->owner && b0->name == b1->name;
        return Ref::steal(boolean(eq == (op == CmpOp::Eq)));
    }
    if (is_kind(a, Kind::Slice) && is_kind(b, Kind::Slice)) {   // slice_richcompare: as (start, stop, step)
        auto *s0 = static_cast<SliceObject*>(a.object()), *s1 = static_cast<SliceObject*>(b.object());
        Ref t0 = tuple_new({s0->start, s0->stop, s0->step}), t1 = tuple_new({s1->start, s1->stop, s1->step});
        return sequence_compare(op, t0.get(), t1.get(), false);
    }
    if (is_kind(a, Kind::CodeKind) && is_kind(b, Kind::CodeKind)) {   // code_richcompare: == and != only
        if (op != CmpOp::Eq && op != CmpOp::Ne) return Ref::steal(Obj::of(NOTIMPLEMENTED));
        // A staged compile has the group the build assigned. A function's
        // copies share one compiled body, and may differ only in co_flags.
        auto* left = static_cast<CodeObject*>(a.object());
        auto* right = static_cast<CodeObject*>(b.object());
        bool eq = left->staged || right->staged
            ? left->staged && right->staged && left->staged->group == right->staged->group
            : left->body == right->body && left->code->flags == right->code->flags;
        return Ref::steal(boolean(eq == (op == CmpOp::Eq)));
    }
    if (is_kind(a, Kind::Cell) && is_kind(b, Kind::Cell)) {   // cell_richcompare: by what they hold, an empty cell before anything else
        Obj x = static_cast<Cell*>(a.object())->value, y = static_cast<Cell*>(b.object())->value;
        if (!x.is_unset() && !y.is_unset()) return compare(op, x, y);   // PyObject_RichCompare, the whole protocol and its TypeError
        return Ref::steal(boolean(ordered(op, y.is_unset() ? 1 : 0, x.is_unset() ? 1 : 0)));   // Py_RETURN_RICHCOMPARE(b == NULL, a == NULL, op)
    }
    if ((op == CmpOp::Eq || op == CmpOp::Ne) && a == b && !is_heap_obj(a)) return Ref::steal(boolean(op == CmpOp::Eq));
    return Ref::steal(Obj::of(NOTIMPLEMENTED));
}

namespace {
const char* cmp_name(CmpOp op) {
    switch (op) {
        case CmpOp::Lt: return "__lt__";
        case CmpOp::Le: return "__le__";
        case CmpOp::Eq: return "__eq__";
        case CmpOp::Ne: return "__ne__";
        case CmpOp::Gt: return "__gt__";
        default: return "__ge__";
    }
}
CmpOp swapped(CmpOp op) {
    switch (op) {
        case CmpOp::Lt: return CmpOp::Gt;
        case CmpOp::Le: return CmpOp::Ge;
        case CmpOp::Gt: return CmpOp::Lt;
        case CmpOp::Ge: return CmpOp::Le;
        default: return op;
    }
}
Ref compare_side(Obj self, Obj other, CmpOp op) {
    if (is_heap_obj(self) || overridden(self, cmp_name(op)) ||
        (is_kind(self, Kind::Proxy) && (op == CmpOp::Eq || op == CmpOp::Ne)))
        return call_special(self, cmp_name(op), {other});
    return native_compare(op, self, other);
}
}  // namespace

Ref compare_one_side(Obj self, Obj other, CmpOp op) { return compare_side(self, other, op); }

// do_richcompare: a subclass's reflected method first, then the left operand's, then the
// reflected; == and != fall back to identity, the orderings fail
Ref compare(CmpOp op, Obj a, Obj b) {
    check_native_stack(" in comparison");        // PyObject_RichCompare's _Py_EnterRecursiveCall
    switch (op) {
        case CmpOp::Is: return Ref::steal(boolean(a == b));
        case CmpOp::IsNot: return Ref::steal(boolean(a != b));
        case CmpOp::In: return Ref::steal(boolean(contains(b, a)));
        case CmpOp::NotIn: return Ref::steal(boolean(!contains(b, a)));
        default: break;
    }
    if (is_kind(a, Kind::Float) && is_kind(b, Kind::Float)) return Ref::steal(boolean(ordered_double(op, float_value(a), float_value(b))));   // exact floats
    if (is_exact_str(a) && is_exact_str(b))      // unicode_richcompare of two exact strs: what native_compare answers, with nothing asked on the way
        return Ref::steal(boolean(ordered(op, std::string_view(static_cast<const Str*>(a.object())->text), std::string_view(static_cast<const Str*>(b.object())->text))));
    if (set_like_view(a)) {                      // dictview_richcompare: the view's own slot (nothing subclasses a view)
        Ref r = dictview_compare(op, a, b);
        if (!not_implemented(r)) return r;
    }
    std::int64_t x, y;
    if (as_exact_int(a, x) && as_exact_int(b, y)) return Ref::steal(boolean(ordered(op, x, y)));
    ClassObject *ta = type_of(a), *tb = type_of(b);
    bool checked_reverse = false;
    if (ta != tb && (is_heap_obj(b) || is_subclass_instance(b)) && is_subclass(tb, ta)) {
        checked_reverse = true;
        Ref r = compare_side(b, a, swapped(op));
        if (!not_implemented(r)) return r;
    }
    Ref r = compare_side(a, b, op);
    if (!not_implemented(r)) return r;
    if (set_like_view(b)) {                      // the reflected slot of a view on the right (a set's own declined it)
        r = dictview_compare(swapped(op), b, a);
        if (!not_implemented(r)) return r;
    }
    if (!checked_reverse) {
        r = compare_side(b, a, swapped(op));
        if (!not_implemented(r)) return r;
    }
    if ((op == CmpOp::Eq || op == CmpOp::Ne) && (presents_as_builtin(a) || presents_as_builtin(b)) && a.is_object() && b.is_object() &&
        a.object()->cls == types().builtin && b.object()->cls == types().builtin)   // the prelude's print and another built-in function
        return Ref::steal(boolean((a == b) == (op == CmpOp::Eq)));
    // a class's own method that declined has answered for that operand, as in binary(): the table speaks of the built-ins'
    // comparisons, which CPython does not reach through a class's own slot (RL-1148)
    if (!overridden(a, cmp_name(op)) && !overridden(b, cmp_name(swapped(op))))
        refuse_unimplemented_operator("cmp", a, symbol(op), b);
    if (op == CmpOp::Eq) return Ref::steal(boolean(a == b));
    if (op == CmpOp::Ne) return Ref::steal(boolean(a != b));
    raise_new("TypeError", std::string("'") + symbol(op) + "' not supported between instances of '" + name_cut(type_of(a)->name, 100) +
                               "' and '" + name_cut(type_of(b)->name, 100) + "'");
}

// __bool__ (a bool, nothing else), else __len__, else true
static bool truth_by_methods(Obj v) {
    bool has = false;
    if (type_lookup(type_of(v), BELLA_NAME("__bool__")) == None())    // slot_nb_bool (RL-306)
        raise_new("TypeError", "'" + name_cut(type_of(v)->name, 200) + "' cannot be interpreted as a boolean");
    Ref r = call_special(v, "__bool__", {}, &has);
    if (has) {
        if (!is_kind(r.get(), Kind::Bool))
            raise_new("TypeError", fully_qualified_name(type_of(v)) + ".__bool__() must return a bool, not " + fully_qualified_name(type_of(r.get())));
        return static_cast<BoolObject*>(r.get().object())->value;
    }
    r = call_special(v, "__len__", {}, &has);
    if (has) return length_value(r.get()) != 0;      // as len() takes it (A9-14)
    return true;
}
bool truth(Obj v) {
    if (v.is_small()) return v.small_value() != 0;
    if (v.is_float_word()) return v.word_float() != 0.0;
    Object* o = v.object();
    switch (o->kind) {
        case Kind::Bool: return static_cast<BoolObject*>(o)->value;
        case Kind::Singleton:
            if (o == NOTIMPLEMENTED)                 // TypeError since 3.14 (A9-21)
                raise_new("TypeError", "NotImplemented should not be used in a boolean context");
            return o != NONE;
        case Kind::Str:
            if (!overridden(v, "__bool__") && !overridden(v, "__len__")) return static_cast<Str*>(o)->length != 0;
            return truth_by_methods(v);
        case Kind::Tuple:
            if (!is_subclass_instance(v)) return !static_cast<Tuple*>(o)->items.empty();
            if (!overridden(v, "__bool__") && !overridden(v, "__len__")) return !static_cast<Tuple*>(o)->items.empty();
            return truth_by_methods(v);
        case Kind::List:
            if (!is_subclass_instance(v)) return !static_cast<List*>(o)->items.empty();
            if (!overridden(v, "__bool__") && !overridden(v, "__len__")) return !static_cast<List*>(o)->items.empty();
            return truth_by_methods(v);
        case Kind::Bytes:
        case Kind::ByteArray:
            if (!is_subclass_instance(v) || (!overridden(v, "__bool__") && !overridden(v, "__len__"))) return !bytes_data(v).empty();
            return truth_by_methods(v);
        case Kind::DictView: return static_cast<Dict*>(static_cast<DictView*>(o)->dict.object())->used != 0;
        case Kind::Range: return static_cast<Range*>(o)->length != 0;
        case Kind::BigInt: return true;
        case Kind::Set:
            if (!is_subclass_instance(v) || (!overridden(v, "__bool__") && !overridden(v, "__len__"))) return static_cast<SetObject*>(o)->used != 0;
            return truth_by_methods(v);
        case Kind::IntInstance:
            if (!overridden(v, "__bool__")) return !int_is_zero(v);
            return truth_by_methods(v);
        case Kind::Float: return static_cast<Float*>(o)->value != 0.0;
        case Kind::FloatInstance:
            if (!overridden(v, "__bool__")) return static_cast<Float*>(o)->value != 0.0;
            return truth_by_methods(v);
        case Kind::Complex: return complex_truth(v);
        case Kind::ComplexInstance:
            if (!overridden(v, "__bool__")) return complex_truth(v);
            return truth_by_methods(v);
        case Kind::Dict:                             // a dict subclass's instance asks its class
            if (!is_subclass_instance(v)) return static_cast<Dict*>(o)->used != 0;
            [[fallthrough]];
        case Kind::Class:                            // a class whose metaclass is a Python class
            if (o->kind == Kind::Class && !has_python_type(v)) return true;
            [[fallthrough]];
        case Kind::Instance:
        case Kind::Proxy: return truth_by_methods(v);
        default:                                     // a program's subclass of an extensible kind asks its class (slot_nb_bool, RL-1156)
            if (extended(o) != nullptr) return truth_by_methods(v);
            if (o->kind == Kind::Delta) return datetime_truth(v);   // delta_bool (B3)
            return true;
    }
}

// PyNumber_Index: an int as an exact int, or what __index__ returns
Ref int_index_of(Obj v) {
    if (v.is_small() || is_kind(v, Kind::BigInt)) return Ref::share(v);
    if (is_int(v)) return big_plain(v);
    if (is_heap_obj(v) || is_subclass_instance(v)) {   // nb_index: a class's __index__, a built-in's subclass's too
        bool has = false;
        Ref r = call_special(v, "__index__", {}, &has);
        if (has) {                                   // _PyNumber_Index
            if (r.get().is_small() || is_kind(r.get(), Kind::BigInt)) return r;
            std::string said = fully_qualified_name(type_of(v)) + ".__index__() must return an int, not " + fully_qualified_name(type_of(r.get()));
            if (!is_int(r.get())) raise_new("TypeError", said);
            warn_ex("DeprecationWarning", said + ".  The ability to return an instance of a strict subclass of int "   // issue 17576
                                                 "is deprecated, and may be removed in a future version of Python.");
            return big_plain(r.get());               // PyNumber_Index: _PyLong_Copy
        }
    }
    raise_new("TypeError", "'" + name_cut(type_of(v)->name, 200) + "' object cannot be interpreted as an integer");
}
std::int64_t index_value(Obj v, const char* overflow) {
    std::int64_t x;
    if (as_int(v, x)) return x;
    Ref i = int_index_of(v);
    if (int_fits_i64(i.get(), x)) return x;
    raise_new(overflow, "cannot fit '" + name_cut(type_of(v)->name, 200) + "' into an index-sized integer");
}
std::int64_t ssize_arg(Obj v) {
    Ref i = int_index_of(v);
    std::int64_t x;
    if (!int_fits_i64(i.get(), x)) raise_new("OverflowError", "Python int too large to convert to C ssize_t");
    return x;
}
int c_int_arg(Obj v) {
    Ref i = int_index_of(v);
    std::int64_t x;
    if (!int_fits_i64(i.get(), x) || x < INT32_MIN || x > INT32_MAX) raise_new("OverflowError", "Python int too large to convert to C int");
    return static_cast<int>(x);
}
// getargs' "i": PyLong_AsLong, then a C int's range
int format_i(Obj v) {
    Ref i = is_int(v) ? Ref::share(v) : int_index_of(v);
    std::int64_t x;
    if (!int_fits_i64(i.get(), x)) raise_new("OverflowError", "Python int too large to convert to C long");
    if (x > INT32_MAX) raise_new("OverflowError", "signed integer is greater than maximum");
    if (x < INT32_MIN) raise_new("OverflowError", "signed integer is less than minimum");
    return static_cast<int>(x);
}
std::int64_t clipped_index(Obj v) {
    Ref i = int_index_of(v);
    std::int64_t x;
    if (int_fits_i64(i.get(), x)) return x;
    return int_is_negative(i.get()) ? INT64_MIN : INT64_MAX;
}

// slot_sq_length: a __len__ result converted as an index, never negative
// The room a list makes before it reads an iterable whose hint is `hint` (list_extend_iter_lock_held:
// list_preallocate_exact, list_resize): a hint no host has memory for is MemoryError at once and nothing is read, whether
// the hint is true (`list(range(2**60))`, which had filled the host item by item) or not; a sum past a ssize_t is no
// hint to the C either (RL-1304)
// `before`: the items of the vector that are not the list's (the targets before a starred one: its list is new, RL-1307)
template <class Items> static void make_room(Items& items, std::int64_t hint, std::size_t before = 0) {
    const std::size_t have = items.size() - before;
    if (hint <= 0 || have > static_cast<std::size_t>(PTRDIFF_MAX) - static_cast<std::size_t>(hint)) return;
    const std::size_t room = have + static_cast<std::size_t>(hint);
    if (room > static_cast<std::size_t>(PTRDIFF_MAX) / sizeof(Obj)) raise_no_memory();
    try {
        items.reserve(before + room);
    } catch (const std::bad_alloc&) {
        raise_no_memory();
    } catch (const std::length_error&) {
        raise_no_memory();
    }
}
std::int64_t length_value(Obj v) {
    Ref i = int_index_of(v);
    if (int_is_negative(i.get())) raise_new("ValueError", "__len__() should return >= 0");
    return index_value(i.get());
}

// dict_equal: the same size, and each of a's entries found in b with an equal value; a's entries
// read again at every step, each key and value held while user code runs. A table's entries go by their place; a split one's by
// their keys', whatever order the object's attributes were stored in (refmodel RefDict.equal_order; RL-1246)
bool dict_equal(Dict* a, Dict* b) {
    if (a->used != b->used) return false;
    for (std::size_t i = 0; i < (a->split ? a->split->names.size() : a->entries.size()); ++i) {
        std::size_t ix = i;
        if (a->split) {
            std::int64_t at = detail::entry_of(a, Obj::of(a->split->names[i]));
            if (at < 0) continue;                // the object has no such attribute
            ix = static_cast<std::size_t>(at);
        }
        auto& e = a->entries[ix];
        if (e.key.is_unset()) continue;
        Ref aval = Ref::share(e.value), key = Ref::share(e.key);
        Obj found = dict_find(b, key.get(), e.hash);
        if (found.is_unset()) return false;
        Ref bval = Ref::share(found);
        key = Ref{};
        if (!(aval.get() == bval.get() || truth(compare(CmpOp::Eq, aval.get(), bval.get()).get()))) return false;
    }
    return true;
}

// ---- str() and repr() ----
namespace {
std::string int_text(std::int64_t v) {
    char buf[32];
    auto [end, ec] = std::to_chars(buf, buf + sizeof buf, v);
    return std::string(buf, end);
}
std::string hex(char32_t c, int digits) {
    static const char* d = "0123456789abcdef";
    std::string out;
    for (int i = digits - 1; i >= 0; --i) out += d[(c >> (4 * i)) & 0xF];
    return out;
}
std::string address(Obj v) { return address_text(v); }
std::string str_repr(const Str* s) {
    // unicode_repr: single quotes unless the text has ' and no "
    if (s->ascii) {                              // the common text: bytes that stand for themselves, but quotes, \\ and controls
        bool plain = true;
        for (char b : s->text) plain &= b >= 0x20 && b != 0x7f && b != '\'' && b != '\\';
        if (plain) {
            std::string out;
            out.reserve(s->text.size() + 2);
            out += '\'';
            out += s->text;
            out += '\'';
            return out;
        }
    }
    bool has_single = false, has_double = false;
    for (std::size_t i = 0; i < s->length; ++i) {
        char32_t c = s->at(i);
        has_single |= c == '\'';
        has_double |= c == '"';
    }
    char quote = has_single && !has_double ? '"' : '\'';
    std::string out(1, quote);
    for (std::size_t i = 0; i < s->length; ++i) {
        char32_t c = s->at(i);
        if (c == static_cast<char32_t>(quote) || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c == '\t') out += "\\t";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c < 0x20 || c == 0x7f) out += "\\x" + hex(c, 2);
        else if (c < 0x7f) out += static_cast<char>(c);
        else if (c <= 0xA0 || c == 0xAD) out += "\\x" + hex(c, 2);      // Latin-1's non-printable code points
        else if (c < 0x100) Str::append_utf8(out, c);
        else if (unicode_is_printable(c)) Str::append_utf8(out, c);
        else if (c > 0xFFFF) out += "\\U" + hex(c, 8);
        else out += "\\u" + hex(c, 4);
    }
    out += quote;
    return out;
}
}  // namespace

// type_repr: type's own formatter, which a metaclass's __repr__ reaches through super()
Ref type_repr_of(Obj v) {
    auto* c = static_cast<ClassObject*>(v.object());
    Obj mod = Obj{};
    if (const Obj* m = c->attrs.find(BELLA_NAME("__module__"))) mod = *m;
    const Str* ms = as_str(mod);
    // type_repr: "<class 'module.qualname'>" for a module that is a str other than builtins, else the type's tp_name, which is
    // a class's __name__ (not its __qualname__) and a static type's dotted name (RL-1054)
    if (ms == nullptr || ms->text == "builtins") return str_new("<class '" + c->name + "'>");
    return str_new("<class '" + ms->text + "." + c->qualname + "'>");
}

// tp_repr, whatever it gives; what asks for a str says which method failed to give one
// descr_repr: of object's own, the name alone
static std::string descr_repr(const char* kind, const std::string& name, const ClassObject* owner) {
    if (owner == nullptr || owner == types().object) return std::string("<") + kind + " '" + name + "'>";
    return std::string("<") + kind + " '" + name + "' of '" + owner->name + "' objects>";
}
std::string str_repr_of(const Str* s) { return str_repr(s); }
Ref repr_unchecked(Obj v) {
    if (v.is_small()) {
        if (v.small_value() != 0) check_signals_if_tripped();   // long_to_decimal_string_internal: SIGCHECK once a digit, so not for 0
        char buf[24];                                           // digits and a sign: ASCII
        return str_ascii({buf, std::to_chars(buf, buf + sizeof buf, v.small_value()).ptr});
    }
    if (v.is_float_word()) return str_new(float_text(v.word_float()));
    Object* o = v.object();
    switch (o->kind) {
        case Kind::Bool: return str_new(static_cast<BoolObject*>(o)->value ? "True" : "False");
        case Kind::Singleton: return str_new(static_cast<Singleton*>(o)->repr);
        case Kind::Str:
            if (overridden(v, "__repr__")) return call_special(v, "__repr__", {});
            return str_new(str_repr(static_cast<Str*>(o)));
        case Kind::Class: {
            if (has_python_type(v) && type_lookup(type_of(v), BELLA_NAME("__repr__")) != type_lookup(types().type, BELLA_NAME("__repr__"))) {
                return call_special(v, "__repr__", {});        // the metaclass's __repr__
            }
            return type_repr_of(v);
        }
        case Kind::Bytes:
        case Kind::ByteArray:
            if (overridden(v, "__repr__")) return call_special(v, "__repr__", {});   // a subclass's own, as for a str (RL-696)
            return bytes_repr(v);
        case Kind::IntInstance:
            if (!overridden(v, "__repr__")) return str_new(big_text(v));
            break;
        case Kind::BigInt: return str_new(big_text(v));
        case Kind::FloatInstance:
            if (overridden(v, "__repr__")) break;
            [[fallthrough]];
        case Kind::Float: return str_new(float_text(float_value(v)));
        case Kind::ComplexInstance:
            if (overridden(v, "__repr__")) break;
            [[fallthrough]];
        case Kind::Complex: {
            auto* c = static_cast<Complex*>(o);
            return str_new(complex_text(c->real, c->imag));
        }
        case Kind::SlotDescriptor: {             // member_repr
            auto* d = static_cast<SlotDescriptor*>(o);
            return str_new("<member '" + d->name->text + "' of '" + d->owner->name + "' objects>");
        }
        case Kind::Range: {
            auto* r = static_cast<Range*>(o);
            if (r->big) return str_new(big_range_repr(v));
            check_signals_if_tripped();              // range_repr: "%R" of its start, which is PyObject_Repr
            return str_new("range(" + int_text(r->start) + ", " + int_text(r->stop) +
                           (r->step == 1 ? "" : ", " + int_text(r->step)) + ")");
        }
        case Kind::GetSet: {                         // getset_repr, member_repr
            auto* g = static_cast<GetSet*>(o);
            std::string shown = std::string(o->cls == types().member_descriptor ? "<member '" : "<attribute '") + g->name + "'";
            return str_new(g->owner == types().object ? shown + ">" : shown + " of '" + g->owner->name + "' objects>");   // descr_repr
        }
        case Kind::Slice: {                          // slice_repr
            auto* s = static_cast<SliceObject*>(o);
            Ref a = repr_of(s->start), b = repr_of(s->stop), c = repr_of(s->step);
            return str_new("slice(" + name_arg(a.get())->text + ", " + name_arg(b.get())->text + ", " + name_arg(c.get())->text + ")");
        }
        case Kind::Builtin: {
            auto* b = static_cast<Builtin*>(o);
            std::string_view kind = b->owner != nullptr ? cpython_attribute_kind(b->owner, b->name) : std::string_view{};
            if (b->cls == types().wrapper_descriptor) return str_new(descr_repr("slot wrapper", b->name, b->owner));
            if (b->cls == types().method_wrapper)        // wrapper_repr
                return str_new("<method-wrapper '" + b->name + "' of " + type_of(b->self)->name + " object at " + address(b->self) + ">");
            if (kind == "wrapper_descriptor")            // made some other way than method(): no such object yet
                throw NotImplemented("the repr of " + b->owner->name + "." + b->name + ", a slot wrapper in CPython");
            if (b->self.is_unset() && b->binding != Binding::Function)
                return str_new(descr_repr("method", b->name, b->owner));
            if (b->self.is_unset() && kind == "builtin_function_or_method")      // object.__new__, bound to its type
                return str_new("<built-in method " + b->name + " of type object at " + address(Obj::of(b->owner)) + ">");
            if (!b->self.is_unset() && !is_kind(b->self, Kind::Module))
                return str_new("<built-in method " + b->name + " of " + type_of(b->self)->name + " object at " + address(b->self) + ">");
            return str_new("<built-in function " + b->name + ">");
        }
        case Kind::CodeKind: {                   // code_repr
            const Code* c = static_cast<CodeObject*>(o)->code;
            return str_new(std::string("<code object ") + c->name + " at " + address(v) + ", file \"" + c->filename + "\", line " +
                           std::to_string(c->first_line ? c->first_line : -1) + ">");
        }
        case Kind::PyFunction:
            if (presents_as_builtin(v))
                return str_new("<built-in function " + name_arg(static_cast<PyFunction*>(o)->name.get())->text + ">");
            return str_new("<function " + name_arg(static_cast<PyFunction*>(o)->qualname.get())->text + " at " + address(v) + ">");
        case Kind::Method: {
            auto* m = static_cast<Method*>(o);   // method_repr: __qualname__, else __name__, and "?" for none or one that is no str (RL-749)
            Ref fname = optional_getattr(m->func, BELLA_NAME("__qualname__"));
            if (fname.get().is_unset()) fname = optional_getattr(m->func, BELLA_NAME("__name__"));
            const Str* named = fname.get().is_unset() ? nullptr : as_str(fname.get());
            Ref self = repr_of(m->self);
            return str_new("<bound method " + (named != nullptr ? named->text : std::string("?")) + " of " + name_arg(self.get())->text + ">");
        }
        case Kind::Instance: return call_special(v, "__repr__", {});
        case Kind::Cell: {                       // cell_repr
            Obj held = static_cast<Cell*>(o)->value;
            if (held.is_unset()) return str_new("<cell at " + address(v) + ": empty>");
            return str_new("<cell at " + address(v) + ": " + type_of(held)->name.substr(0, 80) + " object at " + address(held) + ">");
        }
        case Kind::Frame: {                      // frame_repr: "<frame at %p, file %R, line %d, code %S>"
            auto* frame = static_cast<FrameObject*>(o);
            if (frame->record != nullptr) {      // the frame a signal handler was given: the frame it interrupted, while its handlers run
                if (!*frame->live)
                    throw NotImplemented("the repr of the frame a signal handler was given, after its handlers have run (the line it was at then: E-02)");
                Ref file = str_new(frame->code->filename);
                return str_new("<frame at " + address(v) + ", file " + name_arg(repr_of(file.get()).get())->text + ", line " +
                               std::to_string(frame->record->line) + ", code " + frame->code->name + ">");
            }
            throw NotImplemented("the repr of a frame (its file, line and function: E-02)");   // which no other frame of the runtime's gives
        }
        case Kind::Native:                       // object's repr would be another text than CPython's
            if (o->cls == no_instances_yet("frame")) throw NotImplemented("the repr of a frame (its file, line and function: E-02)");
            break;
        default: break;
    }
    if (ReprFn f = container_repr_of(v)) return f(v);   // the containers' own (repr.cpp), as their tp_repr
    bool has = false;
    Ref r = call_special(v, "__repr__", {}, &has);
    if (has) return r;
    throw NotImplemented("repr() of '" + type_of(v)->name + "' objects");
}

// PyObject_Repr and PyObject_Str begin with PyErr_CheckSignals(): a handler that is owed runs before the object is asked, in the
// frame that asks, and what it raises comes out of the call (C-7-85)
namespace {
[[noreturn, gnu::cold, gnu::noinline]] void repr_not_str(Obj v, Obj r) {
    raise_new("TypeError", fully_qualified_name(type_of(v)) + ".__repr__() must return a str, not " + fully_qualified_name(type_of(r)));
}
}  // namespace
Ref repr_of(Obj v) {                             // PyObject_Repr
    check_signals_if_tripped();
    check_native_stack(" while getting the repr of an object");
    // a container's own tp_repr straight from here, with the large frame of repr_unchecked's switch off the stack of a nesting
    if (ReprFn f = container_repr_of(v)) return f(v);
    Ref r = repr_unchecked(v);
    if (as_str(r.get()) == nullptr) repr_not_str(v, r.get());
    return r;
}
Ref str_of(Obj v) {                              // PyObject_Str
    check_signals_if_tripped();
    if (is_exact_str(v)) return Ref::share(v);
    check_native_stack(" while getting the str of an object");
    if (v.is_small()) return repr_unchecked(v);  // an exact int: long_to_decimal_string, int's tp_str and tp_repr
    bool own_str = is_kind(v, Kind::Instance) || is_kind(v, Kind::Proxy) ||
                   ((has_python_type(v) || is_subclass_instance(v) || (v.is_object() && datetime_kind(v.object()->kind))) &&
                    type_lookup(type_of(v), BELLA_NAME("__str__")) != type_lookup(types().object, BELLA_NAME("__str__")));
    Ref r = own_str ? call_special(v, "__str__", {}) : repr_unchecked(v);
    if (as_str(r.get()) == nullptr)
        raise_new("TypeError", fully_qualified_name(type_of(v)) + ".__str__() must return a str, not " + fully_qualified_name(type_of(r.get())));
    return r;
}

// ---- attributes ----
namespace {
// the name interned once by each caller: a store and a delete ask at every one (RL-1086)
bool overrides(Obj obj, const Str* name) {
    return type_lookup(type_of(obj), name) != type_lookup(types().object, name);
}
}  // namespace

// the built-in a subclass instance is an object of (its kind's class)
ClassObject* builtin_of(Obj v) {
    if (is_kind(v, Kind::Str)) return types().str;
    if (v.is_float_word()) return types().float_;
    switch (v.object()->kind) {
        case Kind::Dict: return is_frozendict(v) ? types().frozendict : types().dict;
        case Kind::IntInstance: return types().int_;
        case Kind::FloatInstance: return types().float_;
        case Kind::ComplexInstance: return types().complex_;
        case Kind::Tuple: return types().tuple;
        case Kind::List: return types().list;
        case Kind::Set: return static_cast<SetObject*>(v.object())->frozen ? types().frozenset : types().set;
        case Kind::Bytes: return types().bytes;
        case Kind::ByteArray: return types().bytearray;
        case Kind::Reversed: return types().reversed_;
        case Kind::Chain: return types().chain_;
        case Kind::Pairwise: return types().pairwise_;
        case Kind::FilterFalse: return types().filterfalse_;
        case Kind::Combinations: return types().combinations_;
        case Kind::Product: return types().product_;
        case Kind::Permutations: return types().permutations_;
        case Kind::Enumerate: return types().enumerate_;
        case Kind::Zip: return types().zip_;
        case Kind::Map: return types().map_;
        case Kind::Filter: return types().filter_;
        case Kind::IOBase: return types().io_base_;
        case Kind::StringIO: return types().string_io_;
        case Kind::Socket: return builtin_class("_socket.socket");
        case Kind::FileIO: return types().file_io_;
        case Kind::Buffered: return buffered_type_of(v.object()->cls);
        case Kind::BufferedRWPair: return types().buffered_rwpair_;
        case Kind::TextIO: return types().text_io_wrapper_;
        case Kind::NLDecoder: return types().nl_decoder_;
        case Kind::Delta: case Kind::Date: case Kind::DateTime: case Kind::Time: case Kind::TZInfo: case Kind::TimeZone:
            return datetime_builtin_of(v.object()->kind);
        default: return types().object;
    }
}
// The MRO decides: a class before the built-in base overrides it; the built-in's own slot wins over
// whatever comes after it, whether the runtime has the method yet or not (RL-313), and a name the
// built-in does not define in CPython goes on to the classes after it.
bool overrides_builtin(Obj v, const char* name) {
    const Str* n = intern(name);
    ClassObject* builtin = builtin_of(v);
    for (ClassObject* c : type_of(v)->mro) {
        if (c == builtin) {
            if (c->attrs.contains(n) || cpython_has(c->name, name)) return false;
            continue;
        }
        if (c == types().object) return false;
        if (c->attrs.contains(n)) return true;
    }
    return false;
}

Ref type_getattr_given(ClassObject* cls, const Str* name, bool suppress, const Str* given);   // types.cpp
Ref generic_class_getattr(ClassObject* cls, const Str* name, const Str* given, bool suppress);
Ref generic_getattr_given(Obj obj, const Str* name, bool suppress, const Str* given);
Ref super_getattr_given(Obj self, const Str* name, const Str* given);   // super.cpp
Ref module_getattr_given(Obj obj, const Str* name, bool suppress, const Str* given);   // imports.cpp
Ref lazy_getattr_given(Obj obj, const Str* name, const Str* given);
Ref getattr_given(Obj obj, const Str* given, bool suppress);
namespace {
template<bool supplied = false>
Ref getattr_impl(Obj obj, const Str* name, bool suppress = false, Site* site = nullptr, const Str* given = nullptr);

// _PyObject_SetAttributeErrorContext checks the raw cells even when a subclass shadows
// them. Either store may raise, replacing the original exception. Only the exact type
// has known setters for both members.
void attribute_error_context(Obj exc, Obj obj, const Str* name) {
    ClassObject* base = exception_class("AttributeError");
    if (!isinstance(exc, base) || !exception_field(exc, "name").is_unset() || !exception_field(exc, "obj").is_unset()) return;
    if (type_of(exc) == base) {
        set_exception_field(exc, "name", Obj::of(name));
        set_exception_field(exc, "obj", obj);
    } else {
        setattr(exc, BELLA_NAME("name"), Obj::of(name));
        setattr(exc, BELLA_NAME("obj"), obj);
    }
}
}  // namespace

// PyObject_GetAttr: an AttributeError that leaves the lookup without a name and an object gets
// both (set_attribute_error_context), as the suggestions in CPython's report read them
Ref getattr(Obj obj, const Str* name) { return getattr(obj, name, nullptr); }
namespace {
// A module's attribute at a site (phase 2's B2, point 4; docs/l2.md decision 6): through the cell the site keeps, for a module
// whose class is the module type and whose namespace the program sees as it is; the module's own way otherwise (a lazy
// import, an empty cell and the module's __getattr__, a name the type keeps), after which the site learns the name's place,
// unless the type keeps the name (a data descriptor: __class__, __dict__) or the runtime hides it in the import system's module
[[gnu::noinline]] Ref module_attribute(Module* m, const Str* name, Site& site) {
    if (m->cls != types().module) return getattr(Obj::of(m), name, nullptr);   // a subclass's instance: the type's way
    Dict* d = m->program_view == nullptr ? m->dict : nullptr;
    if (d != nullptr) {
        Obj v = namespace_site_get(d, site);
        if (!v.is_unset() && !is_kind(v, Kind::LazyImport)) [[likely]] return Ref::share(v);
    }
    Ref out = getattr(Obj::of(m), name, nullptr);
    if (d != nullptr && d == m->dict && d->cells != nullptr && !d->cells->general && !bootstrap_hides(m, name)) {
        Obj found = type_lookup(types().module, name);
        if (found.is_unset() || !is_data_descriptor(found)) namespace_site_learn(d, site, name);
    }
    return out;
}
}  // namespace
Ref LocalRaise::getattr(Obj obj, const Str* name, Site* site) {
    if (!is_kind(obj, Kind::PyFunction) || type_of(obj) != types().function)
        return bella::getattr(obj, name, site);
    // For this type generic_getattr's suppress only changes the final absence.
    // Descriptor or function-dictionary errors still take getattr_site's catch.
    try {
        Ref out = generic_getattr(obj, name, true);
        if (!out.get().is_unset()) return out;
        attribute_error(obj, name, "'" + name_cut(type_of(obj)->name, 100) + "' object has no attribute '" + name->text + "'");
        return Ref{};
    } catch (const PyError& e) {
        attribute_error_context(e.exc.get(), obj, name);
        rethrow(e);
    }
}

Ref getattr_site(Obj obj, const Str* name, Site* site) {
    if (site != nullptr && obj.is_object() && obj.object()->kind == Kind::Module) [[unlikely]]   // the kind first: one load
        return module_attribute(static_cast<Module*>(obj.object()), name, *site);
    try {
        return getattr_impl(obj, name, false, site);
    } catch (const PyError& e) {
        attribute_error_context(e.exc.get(), obj, name);
        rethrow(e);
    }
}

namespace {
// Whether the type's tp_getattro is PyObject_GenericGetAttr, as _PyObject_GetMethod asks: not a class's, a module's, super's,
// a bound method's, a lazy import's, nor one of the C types getattr_impl reads its own way first. A class with __getattr__ is
// the plan's to tell (object.hpp's MethodLoad::Hooked)
bool generic_getattro(Obj obj) {
    if (!obj.is_object()) return true;
    switch (obj.object()->kind) {
        case Kind::Class: case Kind::Module: case Kind::Super: case Kind::LazyImport: case Kind::Method: return false;
        default: break;
    }
    const ClassObject* c = obj.object()->cls;
    return !c->dict_without_getset && !c->weak_proxy && !c->forwards_attributes && c->state_attributes == nullptr &&
           (types().union_ == nullptr || c != types().union_);
}
std::string missing_text(Obj obj, const Str* name);
Ref getattr_generic_kind(Obj obj, const Str* name, Site* site);
// The built-in types whose CPython objects have no dict pointer and whose tp_getattro is PyObject_GenericGetAttr, an exact
// object of one (a subclass's object has attribute storage and its own path): int, float, str, bytes, bytearray, list,
// tuple, dict, set, frozenset. A kind whose CPython type keeps a dict (a function, an exception) is not one of them
bool dictless_builtin(Obj obj) {
    if (obj.is_small() || obj.is_float_word()) return true;
    if (!obj.is_object() || has_attributes(obj.object())) return false;
    switch (obj.object()->kind) {
        case Kind::BigInt: case Kind::Float: case Kind::Str: case Kind::Bytes: case Kind::ByteArray: case Kind::List:
        case Kind::Tuple: case Kind::Dict: case Kind::Set:          // a set and a frozenset alike
            return true;
        default:
            return false;
    }
}
}  // namespace

Ref load_method(Ref& owner, const Str* name, Site* site) {
    Obj obj = owner.get();
    if (!generic_getattro(obj)) {                // PyObject_GetAttr
        Ref out = getattr(obj, name, site);
        owner = Ref{};
        return out;
    }
    // a function the class has, answered by the site's first entry with nothing asked of the object's storage (object.hpp's
    // method_at_site, the model's Runtime._method_at_site; CPython's LOAD_ATTR_METHOD_WITH_VALUES): the owner stays
    if (site != nullptr && is_kind(obj, Kind::Instance)) {
        if (Obj found = method_at_site(static_cast<Instance*>(obj.object()), name, *site); !found.is_unset()) {
            ++site->hits;
            return Ref::share(found);
        }
    }
    Ref out;
    MethodLoad how = MethodLoad::Generic;
    bool stored = false;
    try {
        stored = with_attribute_storage(obj, [&](auto* inst) {
            try {
                out = bella::load_method(inst, name, site, how);
            } catch (const bella::AttributeError&) {
                // member_get's error for an empty slot is its own (PyMember_GetOne): no name and object, unless the
                // class's __getattr__ read it (it raised, or the slot's error reached no hook)
                if (how == MethodLoad::Generic && is_kind(type_lookup(type_of(obj), name), Kind::SlotDescriptor))
                    raise_new("AttributeError", missing_text(obj, name));
                raise_attribute_error(obj, name, missing_text(obj, name));
            } catch (const bella::TypeError& e) {
                raise_new("TypeError", e.what());
            }
        });
    } catch (const PyError& e) {                 // slot_tp_getattr_hook's lookup is PyObject_GetAttr's: set_attribute_error_context
        if (how == MethodLoad::Hooked) attribute_error_context(e.exc.get(), obj, name);
        rethrow(e);
    }
    if (!stored) {
        // an exact object of a built-in type whose CPython type has no dict pointer (no dict to ask after the class): the
        // class's method descriptor comes with the object, no bound method made (_PyObject_GetMethod's meth_found; CPython's
        // LOAD_ATTR_METHOD_NO_DICT); anything else the lookup finds is what a plain read gives (C-3-107)
        if (dictless_builtin(obj)) {
            Obj found = type_lookup(type_of(obj), name);
            if (!found.is_unset() && type_of(found)->method_descriptor) {
                out = Ref::share(found);
                how = MethodLoad::Method;
            }
        }
        if (how != MethodLoad::Method) out = getattr_generic_kind(obj, name, site);   // a C++ type's object: what it finds, its errors its own
    }
    if (how != MethodLoad::Method) owner = Ref{};
    return out;
}

// ga_getattro: what types.GenericAlias keeps for itself; attr_exceptions and attr_blocked
bool alias_keeps(const Str* name) {
    static const std::vector<const Str*> kept = [] {
        std::vector<const Str*> out;
        for (const char* n : {"__class__", "__origin__", "__args__", "__unpacked__", "__parameters__", "__typing_unpacked_tuple_args__",
                              "__mro_entries__", "__reduce_ex__", "__reduce__", "__bases__", "__copy__", "__deepcopy__"})
            out.push_back(intern(n));
        return out;
    }();
    return std::find(kept.begin(), kept.end(), name) != kept.end();
}
namespace {
// What an empty slot's error says: PyMember_GetOne's "'%T' object has no attribute '%s'", the type's qualified name and the
// member's own name, which a class may have it under another name; the name looked up is the error's `name`, which the
// attribute lookup adds (RL-576). Anything else the lookup did not find is the generic "'%.100s' object has no attribute
// '%U'", tp_name and the name looked up
static const Str* member_named(Obj obj, const Str* name) {   // the member's own name, which a class may have it under another
    Obj found = type_lookup(type_of(obj), name);
    return is_kind(found, Kind::SlotDescriptor) ? static_cast<SlotDescriptor*>(found.object())->name : name;
}
std::string missing_text(Obj obj, const Str* name) {
    Obj found = type_lookup(type_of(obj), name);
    if (is_kind(found, Kind::SlotDescriptor))
        return "'" + fully_qualified_name(type_of(obj)) + "' object has no attribute '" + static_cast<SlotDescriptor*>(found.object())->name->text + "'";
    return "'" + name_cut(type_of(obj)->name, 100) + "' object has no attribute '" + name->text + "'";
}
Ref instance_member(Obj obj, const Str* name) {
    Ref out;
    with_attribute_storage(obj, [&](auto* inst) {
        try {
            out = bella::getattr(inst, name);
        } catch (const bella::AttributeError&) {
            raise_attribute_error(obj, name, missing_text(obj, name));
        } catch (const bella::TypeError& e) {
            raise_new("TypeError", e.what());
        }
    });
    return out;
}
// _PyObject_GenericGetAttrWithDict materializes inline values for a non-exact
// string when the read reaches storage. A data descriptor bypasses that step.
template<class T>
void materialize_for_name(T* inst, const Str* given) {
    if (!is_exact_str(Obj::of(given)) && inst->cls->has_dict && inst->cls->dict_kind == DictKind::Inline && !inst->exposed())
        expose_dict(inst);
}

// With suppress (PyObject_GetOptionalAttr), a name the generic lookup of an instance, a class or a C type's object finds
// nowhere is Unset and no error is made; the other kinds raise, and the caller reads an AttributeError as absent
template<bool supplied>
Ref getattr_impl(Obj obj, const Str* name, bool suppress, Site* site, const Str* given) {
    if (obj.is_object() && obj.object()->cls->dict_without_getset && name == BELLA_NAME("__dict__"))   // local_getattro
        return instance_dict_of(obj);
    if (obj.is_object() && obj.object()->cls->weak_proxy) {   // proxy_getattr
        Object* reached = weak_target(weak_record(obj.object()));
        if (reached == nullptr) raise_new("ReferenceError", "weakly-referenced object no longer exists");
        Ref target = Ref::share(Obj::of(reached));
        return supplied ? getattr_given(target.get(), given, false) : getattr(target.get(), name);
    }
    // union_getattro's cls_attrs: a union's __module__ is its type's, which no entry of the type's dict holds
    if (obj.is_object() && types().union_ != nullptr && type_of(obj) == types().union_ && name == BELLA_NAME("__module__"))
        return supplied ? getattr_given(Obj::of(types().union_), given, false) : getattr(Obj::of(types().union_), name);
    if (obj.is_object() && obj.object()->cls->forwards_attributes && !alias_keeps(name)) {
        Ref origin = instance_member(obj, BELLA_NAME("__origin__"));
        return supplied ? getattr_given(origin.get(), given, false) : getattr(origin.get(), name);
    }
    if (obj.is_object() && obj.object()->cls->state_attributes != nullptr)   // context_getattr: traps and flags from the struct,
        for (const auto& [shown, field] : *obj.object()->cls->state_attributes)  // whatever a subclass's dict holds
            if (name->text == shown->text) return state_get(obj, field);
    if (suppress && is_kind(obj, Kind::Instance) &&
        (name == BELLA_NAME("characters_written") || name == BELLA_NAME("__module__") || name == BELLA_NAME("__weakref__")))
        if (auto field = optional_instance_field(obj, name)) return std::move(*field);
    Ref out;
    if (with_attribute_storage(obj, [&](auto* inst) {
            try {
                if constexpr (supplied) {
                    // Only the canonical key goes into type lookup and the storage layout.
                    // execute hands the original object to the hook, including descriptor misses.
                    auto plan = plan_generic(inst, name, false, suppress).first;
                    if (plan.kind != Plan::DataDescriptor && plan.kind != Plan::Slot && plan.kind != Plan::State)
                        materialize_for_name(inst, given);
                    if (suppress && plan.kind == Plan::Raise) {
                        refuse_absent_attribute(obj, name);
                        return;
                    }
                    out = execute(plan, inst, given);
                } else {
                    out = suppress ? bella::optional_getattr(inst, name) : bella::getattr(inst, name, site);
                }
            } catch (const bella::AttributeError&) {
                if (!suppress) raise_attribute_error(obj, supplied ? given : name, missing_text(obj, name));
            } catch (const bella::TypeError& e) {
                raise_new("TypeError", e.what());
            }
        }))
        return out;
    if constexpr (supplied) {
        if (is_kind(obj, Kind::Class)) return type_getattr_given(static_cast<ClassObject*>(obj.object()), name, suppress, given);
        if (is_kind(obj, Kind::Super)) return super_getattr_given(obj, name, given);
        if (is_kind(obj, Kind::Module)) return module_getattr_given(obj, name, suppress, given);
        if (is_kind(obj, Kind::LazyImport)) return lazy_getattr_given(obj, name, given);
        return generic_getattr_given(obj, name, suppress, given);
    }
    if (is_kind(obj, Kind::Class)) return type_getattr(static_cast<ClassObject*>(obj.object()), name, suppress);
    if (is_kind(obj, Kind::Super)) return super_getattr(obj, name);
    if (is_kind(obj, Kind::Module)) return module_getattr(obj, name, suppress);
    if (is_kind(obj, Kind::LazyImport)) return lazy_getattr(obj, name);
    return generic_getattr(obj, name, suppress);
}
// _PyObject_GetMethod's generic lookup of an object of a C++ type: getattr_impl's, without PyObject_GetAttr's context, which
// generic_getattr's "no attribute" has of its own
Ref getattr_generic_kind(Obj obj, const Str* name, Site* site) { return getattr_impl(obj, name, false, site); }
}  // namespace

// Dynamic calls may supply an object distinct from the interned layout key. No sites
// enter this path. PyObject_GetOptionalAttr never augments a suppressed error.
Ref getattr_given(Obj obj, const Str* given, bool suppress) {
    const Str* key = intern(given->text);
    if (given == key) return suppress ? optional_getattr(obj, key) : getattr(obj, key);
    if (suppress && is_kind(obj, Kind::Module)) return module_getattr_given(obj, key, true, given);
    try {
        return getattr_impl<true>(obj, key, suppress, nullptr, given);
    } catch (const PyError& e) {
        if (suppress && is_attribute_error(e)) return Ref{};
        if (!suppress) attribute_error_context(e.exc.get(), obj, given);
        rethrow(e);
    }
}

// ---- a built-in type's own fields (RL-507) ----
namespace {
Obj* state_cell(Obj obj, const Str* name) {
    if (!obj.is_object()) return nullptr;
    const ClassObject* cls = type_of(obj);
    if (cls->state_index.empty()) return nullptr;
    auto at = cls->state_index.find(name);
    if (at == cls->state_index.end()) return nullptr;
    Obj* cell = nullptr;
    with_attribute_storage(obj, [&](auto* inst) { cell = &bella::cell(inst, at->second); });
    return cell;
}
}  // namespace
Ref state_get(Obj obj, const Str* name) {
    Obj* cell = state_cell(obj, name);
    if (cell == nullptr) return getattr(obj, name);
    if (cell->is_unset()) raise_attribute_error(obj, name, "'" + fully_qualified_name(type_of(obj)) + "' object has no attribute '" + name->text + "'");   // a member's empty cell: %T
    return Ref::share(*cell);
}
Ref optional_state(Obj obj, const Str* name) {
    Obj* cell = state_cell(obj, name);
    if (cell == nullptr) return optional_getattr(obj, name);
    return cell->is_unset() ? Ref{} : Ref::share(*cell);
}
void state_set(Obj obj, const Str* name, Obj value) {
    Obj* cell = state_cell(obj, name);
    if (cell == nullptr) {
        setattr(obj, name, value);
        return;
    }
    incref(value);
    decref(std::exchange(*cell, value));         // the new value is kept before the old one is let go
}
void state_del(Obj obj, const Str* name) {
    Obj* cell = state_cell(obj, name);
    if (cell == nullptr) {
        delattr(obj, name);
        return;
    }
    if (cell->is_unset()) raise_new("AttributeError", name->text);   // PyMember_SetOne: the name, and nothing held
    decref(std::exchange(*cell, Obj{}));
}
Ref i_bella_state_get(Obj, Args a) {
    positional_only(a, "_bella_state_get", 2, 3);
    const Str* name = intern(name_arg(a.pos(1))->text);
    if (a.npos == 2) return state_get(a.pos(0), name);
    Ref value = optional_state(a.pos(0), name);
    return value.get().is_unset() ? Ref::share(a.pos(2)) : value;
}
// the store of a C function into its own struct: the field, or, for a member CPython's type has too, the member's store
// (PyObject_GenericSetAttr: whatever __setattr__ a class that derives from the type has)
Ref i_bella_state_set(Obj, Args a) {
    positional_only(a, "_bella_state_set", 3, 3);
    const Str* name = intern(name_arg(a.pos(1))->text);
    if (state_cell(a.pos(0), name) != nullptr) state_set(a.pos(0), name, a.pos(2));
    else invoke(type_lookup(types().object, BELLA_NAME("__setattr__")), {a.pos(0), a.pos(1), a.pos(2)});
    return none_ref();
}

// object.__getattribute__ calls PyObject_GenericGetAttr directly. No fallback hook or outer augmentation.
Ref object_getattribute(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __getattribute__() takes no keyword arguments");
    if (a.npos != 1) raise_new("TypeError", "expected 1 argument, got " + std::to_string(a.npos));
    const Str* n = as_str(a.pos(0));
    if (n == nullptr) raise_new("TypeError", "attribute name must be string, not '" + name_cut(type_of(a.pos(0))->name, 200) + "'");
    refuse_own_hash_name(a.pos(0));              // as the builtin getattr's (the str subclass sweep)
    refuse_name_beside_own_key(self, a.pos(0));
    const Str* key = intern(n->text);
    if (is_kind(self, Kind::Class)) return generic_class_getattr(static_cast<ClassObject*>(self.object()), key, n, false);
    if (is_kind(self, Kind::Instance) || is_subclass_instance(self)) {
        ClassObject* cls = type_of(self);
        Ref found = Ref::share(type_lookup(cls, key));
        if (is_data_descriptor(found.get()) && is_descriptor(found.get()))
            return descr_get(found.get(), self, Obj::of(cls));
        Ref value;
        with_attribute_storage(self, [&](auto* inst) {
            materialize_for_name(inst, n);
            auto [present, v] = detail::instance_storage(inst, key);
            if (present) value = Ref::share(v);
        });
        if (!value.get().is_unset()) return value;
        if (!found.get().is_unset()) return descr_get(found.get(), self, Obj::of(cls));
        refuse_absent_attribute(self, key);
        raise_attribute_error(self, n, missing_text(self, key));
    }
    return generic_getattr_given(self, key, false, n);
}
Ref i_bella_ga_get(Obj, Args a) {                // bootstrap.py's: a generic alias's own member
    positional_only(a, "_bella_ga_get", 2, 2);
    return instance_member(a.pos(0), intern(name_arg(a.pos(1))->text));
}

// a getset with no setter says "not writable"; a member (PyMemberDef) "readonly attribute", whether the runtime has it as a
// member or as a getset of its own that CPython's type has as a member (method.__func__, function.__closure__)
static std::string not_writable(Obj obj, const Str* name) {
    Obj found = type_lookup(type_of(obj), name);
    if (found.is_object() && found.object()->cls == types().member_descriptor) return "readonly attribute";
    for (const ClassObject* c : type_of(obj)->mro)
        if (std::string_view kind = cpython_attribute_kind(c, name->text); !kind.empty()) {
            if (kind == "member_descriptor") return "readonly attribute";
            break;
        }
    std::string owner = is_kind(found, Kind::GetSet) ? static_cast<GetSet*>(found.object())->owner->name : type_of(obj)->name;
    return "attribute '" + name->text + "' of '" + owner + "' objects is not writable";
}

// PyObject_GetOptionalAttr: a module answers without raising (_Py_module_getattro_impl with
// suppress, which treats a pending lazy submodule and a resolving placeholder differently), and so
// does the generic lookup of an instance, a class and a C type's object (RL-1082); what user code or
// another kind raises is caught, and an AttributeError means absent
Ref optional_getattr(Obj obj, const Str* name) {
    if (is_kind(obj, Kind::Module)) return module_getattr(obj, name, true);
    try {
        return getattr_impl(obj, name, true);
    } catch (const PyError& e) {
        if (!is_attribute_error(e)) rethrow(e);
        return Ref{};
    }
}

namespace {
// _PyObject_GenericSetAttrWithDict on an object with no dict: a name its type has, as a getset the
// runtime lacks or as anything else
void read_only_attribute(Obj obj, const Str* name, Obj found) {
    std::string_view kind;
    for (const ClassObject* c : type_of(obj)->mro)
        if (kind.empty()) kind = cpython_attribute_kind(c, name->text);
    // what a descriptor of the type refuses, and a name of a type with no __dict__, carry neither name nor obj: only the
    // "no attribute" of an object with nowhere to put one does (_PyObject_SetAttributeErrorContext; case C-3-54)
    if (kind == "getset_descriptor" || kind == "member_descriptor")
        raise_new("AttributeError", not_writable(obj, name));
    if (!found.is_unset() || !kind.empty())
        raise_new("AttributeError", "'" + name_cut(type_of(obj)->name, 100) + "' object attribute '" + name->text + "' is read-only");
}
}  // namespace

// _PyObject_GenericSetAttrWithDict where the object has no dict (case C-3-54). A name its type has (a method, a class attribute) is
// "read-only", which names nothing and holds no object. A name it lacks is "no attribute", and "no __dict__ for setting new
// attributes" is added only where tp_setattro is the generic one: a class with a __setattr__ or __delattr__ of its own has another.
// A name the runtime keeps on a C type that CPython's type does not have (a static type's __module__, which is its tp_name's; a
// helper of a prelude class) is not found there.
static void refuse_without_dict(Obj obj, const Str* given, const std::string& what) {
    const Str* name = intern(given->text);
    if (what.find("no __dict__ for setting new attributes") == std::string::npos) return;
    const ClassObject* cls = type_of(obj);
    for (const ClassObject* c : cls->mro) {
        if (!c->attrs.contains(name) || (c_type(c) && cpython_attribute_kind(c, name->text).empty())) continue;
        raise_new("AttributeError", "'" + name_cut(cls->name, 100) + "' object attribute '" + name->text + "' is read-only");
    }
    static const Str* const set = intern("__setattr__");
    static const Str* const del = intern("__delattr__");
    for (const ClassObject* c : cls->mro) {      // the nearest class that gives tp_setattro decides
        if (!c->attrs.contains(set) && !c->attrs.contains(del)) continue;
        if (c_type(c)) {                         // a C type's own slot where CPython's type has one: generic, or its own (context_setattr, RL-1175)
            if (cpython_attribute_kind(c, "__setattr__").empty() && cpython_attribute_kind(c, "__delattr__").empty()) continue;
            if (cpython_has("generic_setattro", c->name)) return;
        }
        raise_attribute_error(obj, given, "'" + name_cut(cls->name, 100) + "' object has no attribute '" + name->text + "'");
    }
}
// a store the header refused, from setattr and from object.__setattr__ alike
void raise_set_failed(Obj obj, const Str* name, const std::string& what) {
    refuse_without_dict(obj, name, what);
    raise_attribute_error(obj, name, what.find(' ') == std::string::npos ? "'" + name_cut(type_of(obj)->name, 100) + "' object has no attribute '" + name->text + "'" : what);
}
// a delete the header refused: its own words when it has them; member_delete says the name alone, and that is all the error holds
void raise_delete_failed(Obj obj, const Str* name, const std::string& what) {
    refuse_without_dict(obj, name, what);
    if (what.find(' ') != std::string::npos) raise_attribute_error(obj, name, what);
    const Str* key = intern(name->text);
    if (is_kind(type_lookup(type_of(obj), key), Kind::SlotDescriptor)) raise_new("AttributeError", member_named(obj, key)->text);
    raise_attribute_error(obj, name, "'" + name_cut(type_of(obj)->name, 100) + "' object has no attribute '" + name->text + "'");
}

// PyMember_SetOne on a member with Py_READONLY: "readonly attribute", which names nothing and holds no object, for a store
// and a delete alike, by the name or through object.__setattr__ (RL-538). A Py_T_BOOL member takes True and False alone
// and is never deleted (RL-543). `value` is Unset for a delete.
void check_member_store(const SlotDescriptor* d, Obj value) {
    if (d->readonly) raise_new("AttributeError", "readonly attribute");
    if (!d->boolean) return;
    if (value.is_unset()) raise_new("TypeError", "can't delete numeric/char attribute");
    if (value != boolean(true) && value != boolean(false)) raise_new("TypeError", "attribute value type must be bool");
}
void refuse_readonly_member(Obj obj, const Str* name, Obj value) {
    Obj found = type_lookup(type_of(obj), name);
    if (!is_kind(found, Kind::SlotDescriptor)) return;
    auto* d = static_cast<SlotDescriptor*>(found.object());
    if (d->owner != nullptr) check_member_applies(d, obj);       // descr_setcheck first: a member of a class that is no base (RL-563)
    check_member_store(d, value);
}
// `o.name = v` (STORE_ATTR). At a site (compiled code's place, BELLA_SITE), an instance of a program's class whose class the
// site's entry names stores into its promoted field with nothing asked of the class (CPython's STORE_ATTR_INSTANCE_VALUE;
// object.hpp's store_cached): every check below is the class's state, which its version names, and the entry is learnt only
// after them (store_learning). No other way into the store passes a site (C-3-105)
void setattr_site(Obj obj, const Str* name, Obj value, Site* site) {
    if (site != nullptr && obj.is_object() && obj.object()->kind == Kind::Instance) [[likely]]
        if (store_cached(static_cast<Instance*>(obj.object()), name, value, *site)) return;
    if (is_kind(obj, Kind::Instance) || is_subclass_instance(obj)) {
        static const Str* const setattr_name = intern("__setattr__");
        if (overrides(obj, setattr_name)) {
            call_special(obj, "__setattr__", {Obj::of(name), value});
            return;
        }
        refuse_readonly_member(obj, name, value);
        if (type_lookup(type_of(obj), name).is_unset()) refuse_absent_data_descriptor(obj, name);
        with_attribute_storage(obj, [&](auto* inst) {
            try {
                if constexpr (std::is_same_v<std::remove_pointer_t<decltype(inst)>, Instance>) {
                    if (site != nullptr) {
                        store_learning(inst, name, value, *site);
                        return;
                    }
                }
                bella::setattr(inst, name, value);
            } catch (const bella::AttributeError& e) {
                raise_set_failed(obj, name, e.what());
            }
        });
        return;
    }
    if (is_kind(obj, Kind::Class)) {
        type_setattr(static_cast<ClassObject*>(obj.object()), name, value);
        return;
    }
    if (is_kind(obj, Kind::Module)) {
        if (name == BELLA_NAME("__dict__")) raise_new("AttributeError", "readonly attribute");
        if (name == BELLA_NAME("__class__")) {
            if (!is_kind(value, Kind::Class))
                raise_new("TypeError", "__class__ must be set to a class, not '" + type_of(value)->name + "' object");
            auto* c = static_cast<ClassObject*>(value.object());
            // compatible_for_assignment: two module types may be swapped, immutable or not; the same one changes nothing (RL-1050)
            if (!is_subclass(c, types().module))
                raise_new("TypeError", "__class__ assignment only supported for mutable types or ModuleType subclasses");
            if (c == type_of(obj)) return;
            throw NotImplemented("[P2+] __class__ assignment (spec section 3)");
        }
        if (Obj found = type_lookup(type_of(obj), name); is_kind(found, Kind::GetSet)) {   // ModuleType's own: __annotations__, __annotate__
            static_cast<GetSet*>(found.object())->set(obj, value);
            return;
        }
        if (auto* m = static_cast<Module*>(obj.object()); bootstrap_hides(m, name)) refuse_bootstrap_assignment(m, name);
        refuse_absent_store(static_cast<Module*>(obj.object()), name);
        dict_set(program_dict(static_cast<Module*>(obj.object())), Obj::of(name), value);
        return;
    }
    Obj found = type_lookup(type_of(obj), name);
    if (name == BELLA_NAME("__class__")) {
        if (!is_kind(value, Kind::Class))
            raise_new("TypeError", "__class__ must be set to a class, not '" + type_of(value)->name + "' object");
        if (!type_of(obj)->heap_type) raise_new("TypeError", "__class__ assignment only supported for mutable types or ModuleType subclasses");
    }
    if (is_kind(found, Kind::GetSet)) {
        auto* g = static_cast<GetSet*>(found.object());
        if (g->set == nullptr)
            raise_new("AttributeError", not_writable(obj, name));
        g->set(obj, value);
        return;
    }
    if (is_kind(obj, Kind::PyFunction) && !presents_as_builtin(obj)) {
        refuse_absent_data_descriptor(obj, name);   // a field of the C type the runtime lacks is no attribute to make (RL-255)
        Ref d = generic_getattr(obj, BELLA_NAME("__dict__"));
        dict_set(static_cast<Dict*>(d.get().object()), Obj::of(name), value);
        return;
    }
    read_only_attribute(obj, name, found);
    raise_attribute_error(obj, name, "'" + name_cut(type_of(obj)->name, 100) + "' object has no attribute '" + name->text +
                                         "' and no __dict__ for setting new attributes");
}

void delattr_given(Obj obj, const Str* name, const Str* given) {
    if (is_kind(obj, Kind::Instance) || is_subclass_instance(obj)) {
        static const Str* const delattr_name = intern("__delattr__");
        if (overrides(obj, delattr_name)) {
            call_special(obj, "__delattr__", {Obj::of(given)});
            return;
        }
        refuse_readonly_member(obj, name, Obj{});
        if (type_lookup(type_of(obj), name).is_unset()) refuse_absent_data_descriptor(obj, name);
        if (name == BELLA_NAME("__class__")) {   // the data descriptor of object's: its setter (object_set_class) refuses (RL-1155)
            if (Obj found = type_lookup(type_of(obj), name); is_kind(found, Kind::GetSet) && static_cast<GetSet*>(found.object())->deletable) {
                static_cast<GetSet*>(found.object())->set(obj, Obj{});
                return;
            }
        }
        with_attribute_storage(obj, [&](auto* inst) {
            try {
                bella::delattr(inst, name);
            } catch (const bella::AttributeError& e) {
                raise_delete_failed(obj, given, e.what());
            }
        });
        return;
    }
    if (is_kind(obj, Kind::Class)) {
        type_delattr(static_cast<ClassObject*>(obj.object()), name);
        return;
    }
    if (is_kind(obj, Kind::Module)) {            // _PyObject_GenericSetAttrWithDict's deletion
        if (name == BELLA_NAME("__dict__")) raise_new("AttributeError", "readonly attribute");
        if (Obj found = type_lookup(type_of(obj), name); is_kind(found, Kind::GetSet)) {   // ModuleType's own, through their setters
            static_cast<GetSet*>(found.object())->set(obj, Obj{});
            return;
        }
        if (bootstrap_hides(static_cast<Module*>(obj.object()), name) ||     // not an attribute of the module, as in CPython
            !dict_del(program_dict(static_cast<Module*>(obj.object())), Obj::of(given))) {
            refuse_absent_attribute(obj, name);  // one CPython's module has and the runtime's lacks: a stop, as a read is (RL-1065)
            raise_attribute_error(obj, given, "'" + name_cut(type_of(obj)->name, 100) + "' object has no attribute '" + name->text + "'");
        }
        return;
    }
    // a C++ type's getset (a member): deleted through its setter when it allows that (super's
    // members say `readonly attribute`), else not writable
    if (Obj found = type_lookup(type_of(obj), name); is_kind(found, Kind::GetSet)) {
        auto* g = static_cast<GetSet*>(found.object());
        if (!g->deletable)
            raise_new("AttributeError", not_writable(obj, name));
        g->set(obj, Obj{});
        return;
    }
    if (is_kind(obj, Kind::PyFunction) && !presents_as_builtin(obj)) {   // from the function's own dict, as the store goes into it
        if (type_lookup(type_of(obj), name).is_unset()) refuse_absent_data_descriptor(obj, name);
        Ref d = generic_getattr(obj, BELLA_NAME("__dict__"));
        if (!dict_del(static_cast<Dict*>(d.get().object()), Obj::of(given)))
            raise_attribute_error(obj, given, "'" + name_cut(type_of(obj)->name, 100) + "' object has no attribute '" + name->text + "'");
        return;
    }
    read_only_attribute(obj, name, type_lookup(type_of(obj), name));
    if (!is_kind(obj, Kind::PyFunction))
        raise_attribute_error(obj, given, "'" + name_cut(type_of(obj)->name, 100) + "' object has no attribute '" + name->text +
                                             "' and no __dict__ for setting new attributes");
    throw NotImplemented("del of an attribute of a '" + type_of(obj)->name + "' object");
}

void delattr(Obj obj, const Str* name) { delattr_given(obj, name, name); }

// ---- items ----
namespace {
// `what`: the type's name in the messages; `range_what`: where the out-of-range message differs
// ("list assignment"). A key with __index__ is an index (_PyIndex_Check); str words it differently.
std::int64_t index_number(Obj key, const char* what) {   // PyNumber_AsSsize_t(item, PyExc_IndexError), its type checked
    std::int64_t i;
    if (!as_int(key, i)) {
        if (!is_int(key) && !has_index_method(key)) {
            if (std::string_view(what) == "string")
                raise_new("TypeError", "string indices must be integers, not '" + name_cut(type_of(key)->name, 200) + "'");
            raise_new("TypeError", std::string(what) + " indices must be integers or slices, not " + name_cut(type_of(key)->name, 200));
        }
        i = index_value(key, "IndexError");
    }
    return i;
}
std::size_t index_in(std::int64_t i, std::size_t size, const char* what, const char* range_what = nullptr) {
    if (i < 0) i += static_cast<std::int64_t>(size);
    if (i < 0 || i >= static_cast<std::int64_t>(size))
        raise_index_error(range_what != nullptr ? range_what : what);
    return static_cast<std::size_t>(i);
}
std::size_t index_of(Obj key, std::size_t size, const char* what, const char* range_what = nullptr) {   // an immutable sequence's
    return index_in(index_number(key, what), size, what, range_what);
}
}  // namespace

namespace {
// PySlice_GetIndicesEx over small ints: (start, stop, step, length)
}  // namespace
SliceBounds slice_unpack(Obj sl, const char* message) {   // PySlice_Unpack: the step, then the start, then the stop
    auto* s = static_cast<SliceObject*>(sl.object());
    auto value = [message](Obj v) {               // _PyEval_SliceIndex
        std::int64_t x;
        if (as_int(v, x)) return x;
        if (!is_int(v) && !has_index_method(v))
            raise_new("TypeError", message);
        return clipped_index(v);
    };
    std::int64_t step = 1;
    if (s->step != None()) {
        step = value(s->step);
        if (step == 0) raise_new("ValueError", "slice step cannot be zero");
        // PySlice_Unpack guards `step = -step`; a walk over a sequence cannot tell a step beyond its
        // length from another, so this one also leaves room for `k += step` past the end
        step = std::clamp(step, -SMALL_MAX, SMALL_MAX);
    }
    std::int64_t start = s->start == None() ? (step < 0 ? INT64_MAX : 0) : value(s->start);
    std::int64_t stop = s->stop == None() ? (step < 0 ? INT64_MIN : INT64_MAX) : value(s->stop);
    return {start, stop, step};
}
std::array<std::int64_t, 4> slice_adjust(SliceBounds b, std::int64_t length) {   // PySlice_AdjustIndices
    auto [start, stop, step] = b;
    if (start < 0) {
        start += length;
        if (start < 0) start = step < 0 ? -1 : 0;
    } else if (start >= length) {
        start = step < 0 ? length - 1 : length;
    }
    if (stop < 0) {
        stop += length;
        if (stop < 0) stop = step < 0 ? -1 : 0;
    } else if (stop >= length) {
        stop = step < 0 ? length - 1 : length;
    }
    std::int64_t n = 0;
    if (step < 0 ? stop < start : start < stop) n = step < 0 ? (start - stop - 1) / -step + 1 : (stop - start - 1) / step + 1;
    return {start, stop, step, n};
}
std::array<std::int64_t, 4> slice_indices(Obj sl, std::int64_t length, const char* message) {
    return slice_adjust(slice_unpack(sl, message), length);
}

// dict_subscript, through the call of __missing__ if any. Even equality in dict_get can change
// which __missing__ the subclass has. Only a miss after both steps can be returned as Unset.
Ref dict_optional_subscript(Obj self, Obj key) {
    Obj v = dict_get(static_cast<Dict*>(self.object()), key);
    if (!v.is_unset()) return Ref::share(v);
    if (is_subclass_instance(self))                  // !PyDict_CheckExact: _PyObject_LookupSpecial(__missing__)
        if (Obj missing = type_lookup(type_of(self), BELLA_NAME("__missing__")); !missing.is_unset()) {
            Ref bound = bind_found(missing, self, Obj::of(type_of(self)));
            return invoke(bound.get(), {key});
        }
    return Ref{};
}
Ref LocalRaise::subscript(Obj obj, Obj key) {
    if (is_exact_dict(obj)) {
        Ref out = dict_optional_subscript(obj, key);
        if (!out.get().is_unset()) return out;
        Ref exc = invoke(Obj::of(exception_class("KeyError")), {key});
        prepare(exc.get());
        return Ref{};
    }
    if (!key.is_small()) return bella::subscript(obj, key);
    if (is_exact_str(obj)) {
        const Str* s = as_str(obj);
        const auto n = static_cast<std::int64_t>(s->length);
        const auto i = key.small_value();
        const auto at = i < 0 ? i + n : i;
        if (at >= 0 && at < n) return str_from_codepoint(s->at(static_cast<std::size_t>(at)));
        index_error("string");
    } else if (is_exact_list(obj) || is_exact_tuple(obj)) {
        if (const Obj* found = item_here(obj, key, true)) return Ref::share(*found);
        index_error(is_exact_list(obj) ? "list" : "tuple");
    } else {
        return bella::subscript(obj, key);
    }
    return Ref{};
}

Ref dict_subscript(Obj self, Obj key) {
    Ref value = dict_optional_subscript(self, key);
    if (!value.get().is_unset()) return value;
    Ref exc = invoke(Obj::of(exception_class("KeyError")), {key});
    raise(exc.get());
}

// PyObject_GetItem and its kin on a type with sq_item alone: the key must be an index, and an index that does
// not fit is an IndexError here, where the slot wrapper itself says OverflowError
// The index it made is what the slot is given (PySequence_GetItem's i): the key's __index__ runs once (review A73's sweep)
static Ref check_sequence_key(Obj obj, Obj key, const Str* name) {
    if (!sequence_slot_of(obj, name)) return Ref{};
    if (type_lookup(type_of(key), BELLA_NAME("__index__")).is_unset())
        raise_new("TypeError", "sequence index must be integer, not '" + name_cut(type_of(key)->name, 200) + "'");
    return int_from_i64(index_value(key, "IndexError"));
}
bool tuple_contains(Obj container, Obj item) { return tuple_items_contain(container, item); }
bool list_contains(Obj container, Obj item) {    // list_contains: the items, each held, also when == raises
    auto& items = static_cast<List*>(container.object())->items;
    for (std::size_t i = 0; i < items.size(); ++i) {
        Ref held = Ref::share(items[i]);
        if (held.get() == item || truth(compare(CmpOp::Eq, held.get(), item).get())) return true;
    }
    return false;
}
Ref list_subscript(Obj obj, Obj key) {           // list_subscript: the items, whatever a subclass says; a slice an exact list
    auto& items = static_cast<List*>(obj.object())->items;
    if (!is_kind(key, Kind::Slice)) {
        std::int64_t i = index_number(key, "list");   // its __index__ first, then the length (RL-1169)
        return Ref::share(items[index_in(i, items.size(), "list")]);
    }
    SliceBounds bounds = slice_unpack(key);
    auto [start, stop, step, n] = slice_adjust(bounds, static_cast<std::int64_t>(items.size()));
    auto* l = new List;
    Ref r = own(l);
    l->items.reserve(static_cast<std::size_t>(n));
    for (std::int64_t i = 0, k = start; i < n; ++i, k += step) {
        incref(items[static_cast<std::size_t>(k)]);
        l->items.push_back(items[static_cast<std::size_t>(k)]);
    }
    return r;
}
Ref tuple_subscript(Obj obj, Obj key) {          // tuple_subscript: the items, whatever a subclass says
    auto& items = static_cast<Tuple*>(obj.object())->items;
    if (!is_kind(key, Kind::Slice)) return Ref::share(items[index_of(key, items.size(), "tuple")]);
    auto [start, stop, step, n] = slice_indices(key, static_cast<std::int64_t>(items.size()));
    if (start == 0 && step == 1 && n == static_cast<std::int64_t>(items.size()) && is_exact_tuple(obj)) return Ref::share(obj);
    std::vector<Obj> out;
    out.reserve(static_cast<std::size_t>(n));
    for (std::int64_t i = 0, k = start; i < n; ++i, k += step) {
        incref(items[static_cast<std::size_t>(k)]);
        out.push_back(items[static_cast<std::size_t>(k)]);
    }
    return tuple_steal(std::move(out));
}
Ref str_subscript(Obj self, Obj key) {
    const Str* s = as_str(self);
    if (!is_kind(key, Kind::Slice)) {
        std::size_t i = index_of(key, s->length, "string");
        return str_from_codepoint(s->at(i));
    }
    auto [start, stop, step, n] = slice_indices(key, static_cast<std::int64_t>(s->length));
    if (start == 0 && step == 1 && n == static_cast<std::int64_t>(s->length) && is_exact_str(self)) return Ref::share(self);   // unicode_result_unchanged
    std::u32string out;
    for (std::int64_t i = 0, k = start; i < n; ++i, k += step) out += s->at(static_cast<std::size_t>(k));
    return str_from_codepoints(out);
}
// PySequence_GetItem. Both iterator callers have nonnegative indices (reversed
// stops before -1). Only sq_item is eligible, even if seq itself is a class.
// The old-protocol iterator gives the method an output for its end (SeqEnd).
Ref sequence_item(Obj seq, std::int64_t index, SeqEnd* end) {
    if (!has_sq_item(seq)) {
        auto name = name_cut(type_of(seq)->name, 200);
        if (!type_lookup(type_of(seq), BELLA_NAME("__getitem__")).is_unset())
            raise_new("TypeError", name + " is not a sequence");
        raise_new("TypeError", "'" + name + "' object does not support indexing");
    }
    if (index < 0 && !type_lookup(type_of(seq), BELLA_NAME("__len__")).is_unset())
        index += length_value(i_sequence_size(Obj{}, Args{&seq, 1}).get());
    return call_special(seq, "__getitem__", {int_from_i64(index).get()}, nullptr, end);
}
static Ref getitem_impl(Obj obj, Obj given, SeqEnd* end) {
    const Ref index = check_sequence_key(obj, given, BELLA_NAME("__getitem__"));
    const Obj key = index.get().is_unset() ? given : index.get();
    bool slice = is_kind(key, Kind::Slice);
    if (is_kind(obj, Kind::Tuple) && !overridden(obj, "__getitem__")) return tuple_subscript(obj, key);
    if (is_kind(obj, Kind::List) && !overridden(obj, "__getitem__")) return list_subscript(obj, key);
    if (as_str(obj) != nullptr && !overridden(obj, "__getitem__")) return str_subscript(obj, key);
    if (is_bytes_like(obj) && !overridden(obj, "__getitem__")) return bytes_getitem(obj, key);
    if (is_kind(obj, Kind::Range)) {                 // range_subscript
        if (slice) return range_slice(obj, key);
        if (!is_int(key) && !has_index_method(key))
            raise_new("TypeError", "range indices must be integers or slices, not " + name_cut(type_of(key)->name, 200));
        return range_item(obj, int_index_of(key).get());
    }
    if (is_kind(obj, Kind::Dict) && !overridden(obj, "__getitem__")) return dict_subscript(obj, key);
    bool has = false;
    Ref r = call_special(obj, "__getitem__", {key}, &has, end);
    if (has) return r;
    if (is_kind(obj, Kind::Class)) {                 // PyObject_GetItem
        if (obj == Obj::of(types().type)) return generic_alias(obj, key);   // type[int], but not str[int]
        Ref meth = optional_getattr(obj, BELLA_NAME("__class_getitem__"));
        if (!meth.get().is_unset() && meth.get() != None()) return invoke(meth.get(), {key});
        raise_new("TypeError", "type '" + name_cut(static_cast<ClassObject*>(obj.object())->name, 200) + "' is not subscriptable");
    }
    raise_new("TypeError", "'" + name_cut(type_of(obj)->name, 200) + "' object is not subscriptable");
}

Ref getitem(Obj obj, Obj given) {
    // An exact str and an immediate need neither a sequence slot lookup nor __index__.
    // Use str_subscript's bounds check (including its IndexError) and character factory.
    if (given.is_small() && is_exact_str(obj)) {
        const auto* s = static_cast<const Str*>(obj.object());
        return str_from_codepoint(s->at(index_in(given.small_value(), s->length, "string")));
    }
    return getitem_impl(obj, given, nullptr);
}

Ref sequence_fast(Obj v, const char* message) {
    if (is_exact_list(v) || is_exact_tuple(v)) return Ref::share(v);   // PySequence_Fast: an exact list or tuple as it is
    Ref it;
    try {
        it = iter(v);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        raise_new("TypeError", message);
    }
    Ref items = list_new({});
    list_extend(items.get(), it.get());
    return items;
}

// list_ass_subscript with a value. What goes out dies once the list is whole again: a slice's items last to
// first (list_ass_slice), an extended slice's first to last. The slice's bounds are read before the value is
// iterated and fitted to the list as that left it.
static void list_assign_slice(Obj obj, Obj key, Obj value) {
    auto& items = static_cast<List*>(obj.object())->items;
    SliceBounds unpacked = slice_unpack(key);    // PySlice_Unpack once; fitted to the list after the value is made (RL-1169)
    Ref seq;
    if (value == obj) {                          // a[:] = a, a[::-1] = a: list_slice of the storage, whatever its __iter__ gives (RL-1312)
        seq = list_new({});
        auto& copy = static_cast<List*>(seq.get().object())->items;
        copy.reserve(items.size());
        for (Obj v : items) {
            incref(v);
            copy.push_back(v);
        }
    } else {
        seq = sequence_fast(value, "must assign iterable to extended slice");
    }
    auto [start, stop, step, n] = slice_adjust(unpacked, static_cast<std::int64_t>(items.size()));
    const std::vector<Obj>& in = is_kind(seq.get(), Kind::List) ? static_cast<List*>(seq.get().object())->items : static_cast<Tuple*>(seq.get().object())->items;
    std::vector<Obj> garbage;
    if (step == 1) {
        stop = std::max(stop, start);
        auto low = items.begin() + start, high = items.begin() + stop;
        garbage.assign(low, high);
        // Self-assignment already copied the source. No finaliser runs until the splice is complete.
        items.erase(low, high);
        try {
            items.insert(items.begin() + start, in.begin(), in.end());
        } catch (...) {
            // list_ass_slice restores the old contents on failure. The original capacity still suffices.
            items.insert(items.begin() + start, garbage.begin(), garbage.end());
            throw;
        }
        for (Obj v : in) incref(v);
        for (auto it = garbage.rbegin(); it != garbage.rend(); ++it) decref(*it);
        return;
    }
    if (static_cast<std::int64_t>(in.size()) != n)
        raise_new("ValueError", "attempt to assign sequence of size " + std::to_string(in.size()) + " to extended slice of size " + std::to_string(n));
    garbage.reserve(static_cast<std::size_t>(n));
    for (std::int64_t i = 0, k = start; i < n; ++i, k += step) {
        Obj v = in[static_cast<std::size_t>(i)];
        incref(v);
        garbage.push_back(std::exchange(items[static_cast<std::size_t>(k)], v));
    }
    for (Obj old : garbage) decref(old);
}

void list_ass_subscript(Obj obj, Obj key, Obj value) {   // list_ass_subscript: the items, whatever a subclass says; Unset deletes
    auto& items = static_cast<List*>(obj.object())->items;
    if (value.is_unset()) {
        if (is_kind(key, Kind::Slice)) {             // list_ass_subscript with no value
            SliceBounds unpacked = slice_unpack(key);
            auto [start, stop, step, n] = slice_adjust(unpacked, static_cast<std::int64_t>(items.size()));
            if (n == 0) return;
            if (step < 0) {                          // the same items, ascending
                start = start + step * (n - 1);
                step = -step;
            }
            std::vector<Obj> garbage;
            std::vector<Obj> kept;
            kept.reserve(items.size() - static_cast<std::size_t>(n));
            for (std::int64_t i = 0, next = start, left = n; i < static_cast<std::int64_t>(items.size()); ++i) {
                if (left > 0 && i == next) {
                    garbage.push_back(items[static_cast<std::size_t>(i)]);
                    next += step;
                    --left;
                } else {
                    kept.push_back(items[static_cast<std::size_t>(i)]);
                }
            }
            items = std::move(kept);
            // list_ass_slice releases a contiguous run last to first; the extended loop first to last
            if (step == 1) for (auto it = garbage.rbegin(); it != garbage.rend(); ++it) decref(*it);
            else for (Obj v : garbage) decref(v);
            return;
        }
        std::int64_t at = index_number(key, "list");
        std::size_t i = index_in(at, items.size(), "list", "list assignment");
        Obj old = items[i];
        items.erase(items.begin() + static_cast<std::ptrdiff_t>(i));
        decref(old);
        return;
    }
    if (is_kind(key, Kind::Slice)) {
        list_assign_slice(obj, key, value);
        return;
    }
    std::int64_t at = index_number(key, "list");
    std::size_t i = index_in(at, items.size(), "list", "list assignment");
    incref(value);
    Obj old = std::exchange(items[i], value);
    decref(old);
}
void setitem(Obj obj, Obj given, Obj value) {
    // bytearray_assign with no conversion, resize or slot override. Even an exported
    // buffer permits a single-byte overwrite. Leave both errors and their order to
    // the slot if either operand is out of range.
    if (given.is_small() && value.is_small() && is_kind(obj, Kind::ByteArray) && !has_attributes(obj.object())) {
        std::string& data = bytes_data(obj);
        auto i = static_cast<std::uint64_t>(given.small_value());
        auto byte = static_cast<std::uint64_t>(value.small_value());
        if (i < data.size() && byte <= 255) {
            data[i] = static_cast<char>(byte);
            return;
        }
    }
    const Ref index = check_sequence_key(obj, given, BELLA_NAME("__setitem__"));
    const Obj key = index.get().is_unset() ? given : index.get();
    if (is_kind(obj, Kind::List) && !overridden(obj, "__setitem__")) {
        list_ass_subscript(obj, key, value);
        return;
    }
    if (is_dict(obj) && !overridden(obj, "__setitem__")) {
        dict_set(static_cast<Dict*>(obj.object()), key, value);
        return;
    }
    bool has = false;
    call_special(obj, "__setitem__", {key, value}, &has);
    if (has) return;
    // A class with __delitem__ and no __setitem__ has the slot both share (mp_ass_subscript), and slot_mp_ass_subscript asks for
    // the method that is not there: an AttributeError of its name, the key not looked at (review A75, RL-1268)
    if (!type_lookup(type_of(obj), BELLA_NAME("__delitem__")).is_unset()) raise_new("AttributeError", "__setitem__");
    // PyObject_SetItem: on a type with a sequence table and no such slot an index is converted first (its __index__ runs, and
    // one that does not fit is an IndexError), and PySequence_SetItem then says what follows (review A73, RL-1262)
    if (has_sequence_methods(obj) && (is_int(key) || has_index_method(key))) index_value(key, "IndexError");
    raise_new("TypeError", "'" + name_cut(type_of(obj)->name, 200) + "' object does not support item assignment");
}

void delitem(Obj obj, Obj given) {
    const Ref index = check_sequence_key(obj, given, BELLA_NAME("__delitem__"));
    const Obj key = index.get().is_unset() ? given : index.get();
    if (is_dict(obj) && !overridden(obj, "__delitem__")) {
        if (!dict_del(static_cast<Dict*>(obj.object()), key)) {
            Ref exc = invoke(Obj::of(exception_class("KeyError")), {key});
            raise(exc.get());
        }
        return;
    }
    if (is_kind(obj, Kind::List) && !overridden(obj, "__delitem__")) {
        list_ass_subscript(obj, key, Obj{});
        return;
    }
    bool has = false;
    call_special(obj, "__delitem__", {key}, &has);
    if (has) return;
    // as setitem's: a class with __setitem__ alone is asked for its __delitem__ (RL-1268)
    if (!type_lookup(type_of(obj), BELLA_NAME("__setitem__")).is_unset()) raise_new("AttributeError", "__delitem__");
    // PyObject_DelItem: an index goes to PySequence_DelItem, which words it otherwise
    if (has_sequence_methods(obj) && (is_int(key) || has_index_method(key))) {
        index_value(key, "IndexError");
        raise_new("TypeError", "'" + name_cut(type_of(obj)->name, 200) + "' object doesn't support item deletion");
    }
    raise_new("TypeError", "'" + name_cut(type_of(obj)->name, 200) + "' object does not support item deletion");
}

// ---- iteration ----
Ref dict_iter(Obj self) {
    auto* it = new Iterator(Iterator::DictKeysIt, self);
    Ref r = own(it);
    it->size = it->len = static_cast<std::int64_t>(static_cast<Dict*>(self.object())->used);
    return r;
}
Ref dict_reversed(Obj d, int which) {
    auto* it = new Iterator(which == 0 ? Iterator::DictRevKeysIt : which == 1 ? Iterator::DictRevValuesIt : Iterator::DictRevItemsIt, d);
    Ref r = own(it);
    auto* table = static_cast<Dict*>(d.object());
    it->pos = static_cast<std::int64_t>(table->entries.size()) - 1;
    it->size = it->len = static_cast<std::int64_t>(table->used);
    return r;
}
Ref iter(Obj obj) {
    if (is_kind(obj, Kind::Range)) return range_iter(obj);
    if (is_kind(obj, Kind::Tuple) && !overridden(obj, "__iter__")) return own(new Iterator(Iterator::TupleIt, obj));
    if (is_kind(obj, Kind::List) && !overridden(obj, "__iter__")) return own(new Iterator(Iterator::ListIt, obj));
    if (as_str(obj) != nullptr && !overridden(obj, "__iter__")) return own(new Iterator(Iterator::StrIt, obj));
    if (is_bytes_like(obj) && !overridden(obj, "__iter__")) return own(new Iterator(Iterator::BytesIt, obj));
    if (is_kind(obj, Kind::Set) && !overridden(obj, "__iter__")) {
        auto* it = new Iterator(Iterator::SetIt, obj);
        Ref r = own(it);
        it->size = it->len = static_cast<std::int64_t>(static_cast<SetObject*>(obj.object())->used);
        return r;
    }
    // a view of the dict's own types: an OrderedDict's (odict_keys, a C subtype) is iterated as its type says
    bool own_view = is_kind(obj, Kind::DictView) && (obj.object()->cls == types().dict_keys || obj.object()->cls == types().dict_values ||
                                                     obj.object()->cls == types().dict_items);
    if ((is_kind(obj, Kind::Dict) && !overridden(obj, "__iter__")) || own_view) {
        Obj d = obj;
        Iterator::Of of = Iterator::DictKeysIt;
        if (is_kind(obj, Kind::DictView)) {
            auto* view = static_cast<DictView*>(obj.object());
            d = view->dict;
            of = view->which == DictView::Keys ? Iterator::DictKeysIt : view->which == DictView::Values ? Iterator::DictValuesIt
                                                                                                          : Iterator::DictItemsIt;
        }
        auto* it = new Iterator(of, d);
        Ref r = own(it);
        it->size = it->len = static_cast<std::int64_t>(static_cast<Dict*>(d.object())->used);
        return r;
    }
    if (is_kind(obj, Kind::Iterator)) return Ref::share(obj);
    if (obj.is_object() && own_iternext_kind(obj.object()->kind) && !overridden(obj, "__iter__")) {
        if (Kind k = obj.object()->kind; k == Kind::IOBase || k == Kind::StringIO || k == Kind::FileIO || k == Kind::Buffered || k == Kind::BufferedRWPair ||
            k == Kind::TextIO)
            return iobase_iter(obj);   // iobase_iter: the closed check first
        return Ref::share(obj);                  // PyObject_SelfIter
    }
    // slot_tp_iter: __iter__ = None makes it not iterable, __getitem__ or not (G9 2.8)
    if (type_lookup(type_of(obj), BELLA_NAME("__iter__")) == None())
        raise_new("TypeError", "'" + name_cut(type_of(obj)->name, 200) + "' object is not iterable");
    bool has = false;
    Ref r = call_special(obj, "__iter__", {}, &has);
    if (has) {
        if (type_lookup(type_of(r.get()), BELLA_NAME("__next__")).is_unset() && !is_kind(r.get(), Kind::Iterator))
            raise_new("TypeError", fully_qualified_name(type_of(obj)) + ".__iter__() must return an iterator, not " +
                                       fully_qualified_name(type_of(r.get())));
        return r;
    }
    if (is_sequence(obj)) return own(new Iterator(Iterator::SeqIt, obj));
    raise_new("TypeError", "'" + name_cut(type_of(obj)->name, 200) + "' object is not iterable");
}

namespace {
// The C++ iterators' tp_iternext: an item, or Unset at their end, where one lets go of what it iterates. An error is the
// iterator's own (a dict or a set changed in size, the old protocol's __getitem__); none raises a StopIteration
Ref iterator_next(Obj itv) {
    auto* it = static_cast<Iterator*>(itv.object());
    if (it->seq.is_unset()) return Ref{};
    auto finish = [&]() { decref(std::exchange(it->seq, Obj{})); return Ref{}; };
    // dictiter_iternextitem's end: the iterator's own pair again when nothing else holds it, the new key and value put in
    // before the old ones are let go, and the hash it kept forgotten (_PyTuple_Recycle); else a new pair. The last pair's
    // key and value so stay alive in the iterator until its next step or its end (RL-584)
    auto pair = [&](Obj key, Obj value) {
        auto* kept = static_cast<Tuple*>(it->result.object());
        if (kept->refs != 1) return tuple_new({key, value});
        incref(key);
        incref(value);
        Obj old_key = std::exchange(kept->items[0], key), old_value = std::exchange(kept->items[1], value);
        kept->hash = -1;
        Ref out = Ref::share(it->result);
        decref(old_key);
        decref(old_value);
        return out;
    };
    switch (it->of) {
        case Iterator::RangeIt: {
            auto* r = static_cast<Range*>(it->seq.object());
            if (it->pos >= r->length) return Ref{};      // rangeiter_next: nothing to let go of, and __reduce__ says where it stands
            auto at = static_cast<std::uint64_t>(r->start) + static_cast<std::uint64_t>(r->step) * static_cast<std::uint64_t>(it->pos++);
            return int_from_i64(static_cast<std::int64_t>(at));   // range_iter has seen that each value fits
        }
        case Iterator::LongRangeIt: {
            return long_range_next(static_cast<List*>(it->seq.object())->items);   // longrangeiter_next: its start, step and length stay
        }
        case Iterator::TupleIt: {
            auto& items = static_cast<Tuple*>(it->seq.object())->items;
            if (static_cast<std::size_t>(it->pos) >= items.size()) return finish();
            return Ref::share(items[static_cast<std::size_t>(it->pos++)]);
        }
        // listiter_next, listreviter_next, bytearrayiter_next: an index below 0 gives nothing and keeps the sequence (where
        // __setstate__ put it, or a reverse iterator that has given its last item); one past the sequence lets go of it
        case Iterator::ListIt: {
            auto& items = static_cast<List*>(it->seq.object())->items;
            if (it->pos < 0) return Ref{};
            if (static_cast<std::size_t>(it->pos) >= items.size()) { it->pos = -1; return finish(); }
            return Ref::share(items[static_cast<std::size_t>(it->pos++)]);
        }
        case Iterator::ListRevIt: {                  // the list as it is at each step
            auto& items = static_cast<List*>(it->seq.object())->items;
            if (it->pos < 0) return Ref{};
            if (static_cast<std::size_t>(it->pos) >= items.size()) { it->pos = -1; return finish(); }
            return Ref::share(items[static_cast<std::size_t>(it->pos--)]);
        }
        case Iterator::BytesIt: {                    // a bytearray's as it is at each step
            const std::string& s = bytes_data(it->seq);
            if (it->pos < 0) return Ref{};
            if (static_cast<std::size_t>(it->pos) >= s.size()) { it->pos = -1; return finish(); }
            return Ref::steal(Obj::small(static_cast<unsigned char>(s[static_cast<std::size_t>(it->pos++)])));
        }
        case Iterator::StrIt: {
            auto* s = static_cast<Str*>(it->seq.object());
            if (static_cast<std::size_t>(it->pos) >= s->length) return finish();
            return str_from_codepoint(s->at(static_cast<std::size_t>(it->pos++)));
        }
        case Iterator::SetIt: {                  // table order; a change of size fails, and keeps failing (A9-12)
            auto* st = static_cast<SetObject*>(it->seq.object());
            if (it->size == -2 || static_cast<std::int64_t>(st->used) != it->size) {
                it->size = -2;
                raise_new("RuntimeError", "Set changed size during iteration");
            }
            while (static_cast<std::size_t>(it->pos) < st->table.size() && st->table[static_cast<std::size_t>(it->pos)].key.is_unset())
                ++it->pos;
            if (static_cast<std::size_t>(it->pos) >= st->table.size()) return finish();
            --it->len;
            return Ref::share(st->table[static_cast<std::size_t>(it->pos++)].key);
        }
        case Iterator::SeqIt: {                  // the old protocol: __getitem__(0), (1)... until IndexError
            if (it->pos == INT64_MAX) raise_new("OverflowError", "iter index too large");   // iter_iternext; __setstate__ can put it there
            try {
                SeqEnd end;                      // a recursive step has its own output, never this one
                Ref v = sequence_item(it->seq, it->pos, &end);
                if (!end.error) {
                    ++it->pos;
                    return v;
                }
            } catch (const PyError& e) {
                if (!isinstance(e.exc.get(), exception_class("IndexError")) &&
                    !isinstance(e.exc.get(), exception_class("StopIteration")))
                    rethrow(e);
            }
            // iter_iternext: PyErr_Clear before detaching the sequence. Either error's
            // traceback can release locals whose finalisers step this same iterator.
            return finish();
        }
        case Iterator::DictRevKeysIt:                // dictreviter_iter_lock_held
        case Iterator::DictRevValuesIt:
        case Iterator::DictRevItemsIt: {
            auto* d = static_cast<Dict*>(it->seq.object());
            if (it->size == -2 || static_cast<std::int64_t>(d->used) != it->size) {
                it->size = -2;
                raise_new("RuntimeError", "dictionary changed size during iteration");
            }
            // a table rebuilt shorter under it (a resize packs the entries) leaves it past the end, and it ends there (a split
            // table has an entry for each value, so there the place is always one of them)
            if (it->pos >= static_cast<std::int64_t>(d->entries.size())) return finish();
            std::int64_t i = it->pos;
            while (i >= 0 && d->entries[static_cast<std::size_t>(i)].key.is_unset()) --i;
            if (i < 0) return finish();
            if (it->len == 0) {                      // an entry it did not expect: the rebuilt table put one back under it
                finish();
                raise_new("RuntimeError", "dictionary keys changed during iteration");
            }
            it->pos = i - 1;
            --it->len;
            auto& e = d->entries[static_cast<std::size_t>(i)];
            if (it->of == Iterator::DictRevKeysIt) return Ref::share(e.key);
            if (it->of == Iterator::DictRevValuesIt) return Ref::share(e.value);
            return pair(e.key, e.value);
        }
        case Iterator::DictKeysIt:
        case Iterator::DictValuesIt:
        case Iterator::DictItemsIt: {
            auto* d = static_cast<Dict*>(it->seq.object());
            if (it->size == -2 || static_cast<std::int64_t>(d->used) != it->size) {
                it->size = -2;
                raise_new("RuntimeError", "dictionary changed size during iteration");
            }
            while (static_cast<std::size_t>(it->pos) < d->entries.size() &&
                   d->entries[static_cast<std::size_t>(it->pos)].key.is_unset()) ++it->pos;
            if (static_cast<std::size_t>(it->pos) >= d->entries.size()) return finish();
            // an entry the iterator did not expect: a key was deleted and another added, the size
            // the same; the iterator is exhausted as it fails (dictiter_iternextkey, A10-10)
            if (it->len == 0) {
                finish();
                raise_new("RuntimeError", "dictionary keys changed during iteration");
            }
            --it->len;
            auto& e = d->entries[static_cast<std::size_t>(it->pos++)];
            if (it->of == Iterator::DictKeysIt) return Ref::share(e.key);
            if (it->of == Iterator::DictValuesIt) return Ref::share(e.value);
            return pair(e.key, e.value);
        }
    }
    return Ref{};
}
}  // namespace

// update_one_slot: inheriting a native wrapper (also copying it onto a
// subclass) installs the native function. slot_tp_iternext, in contrast,
// looks up __next__ afresh each time, even if it has since disappeared.
Ref IterNext::operator()(Obj it) const {
    return native ? native(it) : call_as_method(written, it, {});
}
Ref IterNext::advance(Obj it) const {
    try {
        return (*this)(it);
    } catch (const PyError& e) {
        if (isinstance(e.exc.get(), exception_class("StopIteration"))) return Ref{};
        rethrow(e);
    }
}
namespace {
Ref missing_step(Obj it) {
    raise_new("TypeError", "'" + name_cut(type_of(it)->name, 200) + "' object is not iterable");
}
Ref python_step(Obj it) {
    bool found = false;
    Ref item = call_special(it, "__next__", {}, &found);
    if (!found) raise_new("AttributeError", "__next__");
    return item;
}
}  // namespace
IterNext iternext_slot(Obj it) {
    if (is_kind(it, Kind::Iterator)) return {iterator_next};
    if (is_kind(it, Kind::Generator)) return {gen_next};
    const Str* name = BELLA_NAME("__next__");
    Obj next = type_lookup(type_of(it), name);
    if (it.is_object() && own_iternext_kind(it.object()->kind) &&
        (!is_subclass_instance(it) || next == type_lookup(builtin_of(it), name)))
        return {own_iternext};
    if (is_kind(next, Kind::Builtin) && type_of(next) == types().wrapper_descriptor) {
        auto* method = static_cast<Builtin*>(next.object());
        if (!method->written.get().is_unset() && method->name == "__next__" &&
            is_subclass(type_of(it), method->owner) && immutable_type(method->owner))
            return {nullptr, next};
    }
    return {next.is_unset() ? missing_step : python_step};
}

// The same saved slot for a loop written in a prelude. Pass the iterator to the
// unbound step each time: no allocation per loop, no new owner of the iterator.
// Like next(it), expose an explicit StopIteration, including its value.
namespace {
template<Ref (*step)(Obj)> Ref step_function() {
    static const Obj fn = own(new Builtin("_iterator_step", [](Obj, Args a) -> Ref {
        Ref item = step(a.pos(0));
        if (!is_end(item)) return item;
        Ref exc = invoke(Obj::of(exception_class("StopIteration")), {});
        raise(exc.get());
    })).release();
    return Ref::share(fn);
}
}  // namespace
Ref i_save_next(Obj, Args a) {
    IterNext slot = iternext_slot(a.pos(0));
    if (!slot.native) return Ref::share(slot.written);
    if (slot.native == iterator_next) return step_function<iterator_next>();
    if (slot.native == gen_next) return step_function<gen_next>();
    if (slot.native == own_iternext) return step_function<own_iternext>();
    if (slot.native == python_step) return step_function<python_step>();
    return step_function<missing_step>();
}

Ref iternext(Obj itv) {
    if (is_kind(itv, Kind::Iterator)) return iterator_next(itv);
    // A native iterator, unless the object's class has a __next__ of its own (slot_tp_iternext)
    if (itv.is_object() && own_iternext_kind(itv.object()->kind) && !overridden(itv, "__next__")) return own_iternext(itv);
    if (is_kind(itv, Kind::Generator)) return gen_next(itv);   // gen_iternext: Unset when it returned None
    bool has = false;                            // slot_tp_iternext: __next__, whose StopIteration is the caller's to see
    Ref v = call_special(itv, "__next__", {}, &has);
    if (has) return v;
    raise_new("TypeError", "'" + name_cut(type_of(itv)->name, 200) + "' object is not iterable");
}

Ref for_next(Obj itv) {                          // FOR_ITER: a StopIteration the iterator raised ends the loop as its end does
    if (is_kind(itv, Kind::Iterator)) return iterator_next(itv);
    try {
        return iternext(itv);
    } catch (const PyError& e) {
        if (isinstance(e.exc.get(), exception_class("StopIteration"))) return Ref{};
        rethrow(e);
    }
}

// ---- what a built-in iterator answers about itself: __length_hint__, __reduce__ and __setstate__ ----
// One function for each name, over the iterator's kind; the receiver is an iterator of the type the method was taken from
// (a method descriptor checks that), and none of these types has subclasses.
std::int64_t ssize_state(Obj v) {                // PyLong_AsSsize_t: an int itself, which an object with __index__ is not
    if (!is_int(v)) raise_new("TypeError", "an integer is required");
    std::int64_t x;
    if (!int_fits_i64(v, x)) raise_new("OverflowError", "Python int too large to convert to C ssize_t");
    return x;
}
namespace {
std::int64_t sequence_size(const Iterator* it) {   // of a list's, a tuple's, a str's and a bytes-like's iterator
    switch (it->of) {
        case Iterator::TupleIt: return static_cast<std::int64_t>(static_cast<Tuple*>(it->seq.object())->items.size());
        case Iterator::StrIt: return static_cast<std::int64_t>(static_cast<Str*>(it->seq.object())->length);
        case Iterator::BytesIt: return static_cast<std::int64_t>(bytes_data(it->seq).size());
        default: return static_cast<std::int64_t>(static_cast<List*>(it->seq.object())->items.size());
    }
}
bool of_a_table(const Iterator* it) {            // a dict's or a set's: its size when it began, and what is still to come
    switch (it->of) {
        case Iterator::RangeIt: case Iterator::LongRangeIt: case Iterator::TupleIt: case Iterator::ListIt: case Iterator::ListRevIt:
        case Iterator::StrIt: case Iterator::BytesIt: case Iterator::SeqIt: return false;
        default: return true;
    }
}
std::int64_t table_used(const Iterator* it) {
    if (it->of == Iterator::SetIt) return static_cast<std::int64_t>(static_cast<SetObject*>(it->seq.object())->used);
    return static_cast<std::int64_t>(static_cast<Dict*>(it->seq.object())->used);
}
}  // namespace
Ref iterator_length_hint(Obj self, Args a) {
    noargs(a, type_of(self)->name + ".__length_hint__");
    auto* it = static_cast<Iterator*>(self.object());
    auto count = [](std::int64_t n) { return int_from_i64(n < 0 ? 0 : n); };
    if (it->seq.is_unset()) return count(0);
    if (of_a_table(it)) return count(it->size == table_used(it) ? it->len : 0);   // dictiter_len, setiter_len: nothing once the size has changed
    switch (it->of) {
        case Iterator::RangeIt: return count(static_cast<Range*>(it->seq.object())->length - it->pos);
        case Iterator::LongRangeIt: return Ref::share(static_cast<List*>(it->seq.object())->items[2]);   // an int of any size
        case Iterator::ListIt:
        case Iterator::BytesIt: return count(it->pos < 0 ? 0 : sequence_size(it) - it->pos);   // listiter_len, bytearrayiter_length_hint
        case Iterator::ListRevIt: return count(sequence_size(it) < it->pos + 1 ? 0 : it->pos + 1);   // listreviter_len
        case Iterator::SeqIt: {                      // iter_len: the sequence's length now, if its type has one
            if (type_lookup(type_of(it->seq), BELLA_NAME("__len__")).is_unset()) return Ref::share(Obj::of(NOTIMPLEMENTED));
            Ref size = i_sequence_size(Obj{}, Args{&it->seq, 1});
            std::int64_t n = 0;
            int_fits_i64(size.get(), n);
            return count(n - it->pos);              // iter_len reads the current index even if __len__ exhausted it
        }
        default: return count(sequence_size(it) - it->pos);   // tupleiter_len, unicodeiter_len, striter_len
    }
}
Ref iterator_reduce(Obj self, Args a) {
    noargs(a, type_of(self)->name + ".__reduce__");
    auto* it = static_cast<Iterator*>(self.object());
    // _PyEval_GetBuiltin may run Python. List, tuple, str, bytes and old
    // protocol reductions read their position only after the lookup. Range
    // and table iterators first construct the remaining range or list.
    auto over = [](Obj by, Ref of) { Ref args = tuple_new({of.get()}); return tuple_new({by, args.get()}); };
    auto at = [](Obj by, Obj seq, Obj state) { Ref args = tuple_new({seq}); return tuple_new({by, args.get(), state}); };
    if (!of_a_table(it) && it->of != Iterator::RangeIt && it->of != Iterator::LongRangeIt) {
        Ref by = eval_builtin(it->of == Iterator::ListRevIt ? BELLA_NAME("reversed") : BELLA_NAME("iter"));
        if (!it->seq.is_unset() && it->pos >= 0) return at(by.get(), it->seq, int_from_i64(it->pos).get());
        if (it->of == Iterator::ListIt || it->of == Iterator::ListRevIt) return over(by.get(), list_new({}));
        if (it->of == Iterator::StrIt) return over(by.get(), str_new(""));
        return over(by.get(), tuple_new({}));
    }
    switch (it->of) {
        case Iterator::RangeIt: {                    // range_iterator___reduce___impl: the range of what is left, in C longs
            auto* r = static_cast<Range*>(it->seq.object());
            auto from = [&](std::int64_t n) { return static_cast<std::int64_t>(static_cast<std::uint64_t>(r->start) + static_cast<std::uint64_t>(n) * static_cast<std::uint64_t>(r->step)); };
            Ref left = own(new Range(from(it->pos), from(r->length), r->step));
            return at(eval_builtin(BELLA_NAME("iter")).get(), left.get(), None());
        }
        case Iterator::LongRangeIt: {
            Ref left = long_range_left(static_cast<List*>(it->seq.object())->items);
            return at(eval_builtin(BELLA_NAME("iter")).get(), left.get(), None());
        }
        default: {                                   // dictiter_reduce, setiter_reduce: a copy of the iterator run to its end, this one left where it is
            Ref left = list_new({});
            if (!it->seq.is_unset()) {
                auto* copy = new Iterator(it->of, it->seq);
                Ref held = own(copy);
                copy->pos = it->pos;
                copy->size = it->size;
                copy->len = it->len;
                // "dictiterobject tmp = *di": the copy is the struct's, so it walks with this iterator's own pair. Its first
                // step gives that pair, if nothing else held it, and this iterator has it afterwards as the list has (RL-643)
                struct Lent {
                    Iterator* from;
                    Iterator* to;
                    Lent(Iterator* f, Iterator* c) : from(f), to(c) { std::swap(from->result, to->result); }
                    ~Lent() { std::swap(from->result, to->result); }
                } lent(it, copy);
                for (Ref v = for_next(held.get()); !is_end(v); v = next_after(v, held.get())) list_append(left.get(), v.get());
            }
            return over(eval_builtin(BELLA_NAME("iter")).get(), std::move(left));
        }
    }
}
Ref iterator_setstate(Obj self, Args a) {
    onearg(a, type_of(self)->name + ".__setstate__");
    auto* it = static_cast<Iterator*>(self.object());
    Obj state = a.pos(0);
    if (it->of == Iterator::RangeIt) {               // range_iterator___setstate___impl: PyLong_AsLong, clipped to what is left, from where it stands
        Ref index = int_index_of(state);
        std::int64_t by;
        if (!int_fits_i64(index.get(), by)) raise_new("OverflowError", "Python int too large to convert to C long");
        it->pos += std::clamp<std::int64_t>(by, 0, static_cast<Range*>(it->seq.object())->length - it->pos);
        return Ref::share(None());
    }
    if (it->of == Iterator::LongRangeIt) {
        if (!state.is_small() && !is_kind(state, Kind::BigInt))   // PyLong_CheckExact
            raise_new("TypeError", "state must be an int, not " + fully_qualified_name(type_of(state)));
        long_range_move(static_cast<List*>(it->seq.object())->items, state);
        return Ref::share(None());
    }
    std::int64_t index = ssize_state(state);
    if (it->seq.is_unset()) return Ref::share(None());   // exhausted: it stays so
    switch (it->of) {
        case Iterator::ListIt: it->pos = std::clamp<std::int64_t>(index, -1, sequence_size(it)); break;           // listiter_setstate
        case Iterator::ListRevIt: it->pos = std::clamp<std::int64_t>(index, -1, sequence_size(it) - 1); break;    // listreviter_setstate
        case Iterator::BytesIt:
            if (is_kind(it->seq, Kind::ByteArray)) {     // bytearrayiter_setstate: one that stands below 0 stays there
                if (it->pos >= 0) it->pos = std::clamp<std::int64_t>(index, -1, sequence_size(it));
                break;
            }
            [[fallthrough]];
        case Iterator::TupleIt:
        case Iterator::StrIt: it->pos = std::clamp<std::int64_t>(index, 0, sequence_size(it)); break;             // tupleiter_setstate, unicodeiter_setstate, striter_setstate
        case Iterator::SeqIt: it->pos = std::max<std::int64_t>(index, 0); break;                                   // iter_setstate: no end to clip to
        default: break;                              // a dict's and a set's have no __setstate__
    }
    return Ref::share(None());
}

namespace {
// What an unpacking has taken so far, on CPython's stack: an error lets go of it from the last, and of the iterator after
// (unpack_iterable's Error label; review A36, RL-803)
struct Taken {
    std::vector<Ref> refs;
    ~Taken() {
        while (!refs.empty()) refs.pop_back();
    }
};
}  // namespace
void unpack(Obj value, std::span<Ref> targets, int star) {
    Ref it;                                      // declared first: it goes after what was taken
    Taken taken;
    std::vector<Ref>& items = taken.refs;
    if (is_exact_tuple(value) || is_exact_list(value)) {   // UNPACK_SEQUENCE's exact list and tuple; anything else iterates
        auto& src = is_kind(value, Kind::Tuple) ? static_cast<Tuple*>(value.object())->items
                                                : static_cast<List*>(value.object())->items;
        // A fixed unpack into empty temporary slots needs no intermediate vector. Each
        // share is still taken in source order before any Python assignment. No release
        // can re-enter and change src. Keep Taken for errors, stars and occupied slots.
        if (star < 0 && src.size() == targets.size() &&
            std::all_of(targets.begin(), targets.end(), [](const Ref& r) { return r.get().is_unset(); })) {
            for (std::size_t i = 0; i < src.size(); ++i) targets[i] = Ref::share(src[i]);
            return;
        }
        for (Obj v : src) items.push_back(Ref::share(v));
    } else {
        // unpack_iterable: without a star, as many items as targets and one more to tell "too many"; a value with no
        // __iter__ that is no sequence either says so instead of iter()'s message
        try {
            it = iter(value);
        } catch (const PyError& e) {
            if (isinstance(e.exc.get(), exception_class("TypeError")) && type_lookup(type_of(value), BELLA_NAME("__iter__")).is_unset()
                && !sequence_check(value))
                raise_new("TypeError", "cannot unpack non-iterable " + name_cut(type_of(value)->name, 200) + " object");
            rethrow(e);
        }
        std::size_t limit = star < 0 ? targets.size() + 1 : static_cast<std::size_t>(star);
        while (items.size() < limit) {
            Ref v = for_next(it.get());
            if (is_end(v)) break;
            items.push_back(std::move(v));
        }
        if (star >= 0 && items.size() == limit) {
            // the starred target's list is PySequence_List(it): the iterator is asked for an iterator again, then for its
            // hint, and the items come from what it gave (RL-815); that one goes first when a __next__ raises
            Ref second = iter(it.get());
            const IterNext pull = iternext_slot(second.get());
            make_room(items, length_hint(it.get()), items.size());
            for (;;) {
                Ref v = pull.advance(second.get());
                if (is_end(v)) break;
                items.push_back(std::move(v));
            }
        }
    }
    std::size_t n = targets.size();
    if (star < 0) {
        if (items.size() < n)
            raise_new("ValueError", "not enough values to unpack (expected " + std::to_string(n) + ", got " +
                                        std::to_string(items.size()) + ")");
        if (items.size() > n) {                  // an exact list, tuple or dict tells how many it had
            std::size_t have = is_exact_tuple(value) ? static_cast<Tuple*>(value.object())->items.size()
                               : is_kind(value, Kind::List) && !has_attributes(value.object()) ? static_cast<List*>(value.object())->items.size()
                               : is_exact_dict(value) ? static_cast<Dict*>(value.object())->used : 0;
            if (have > n) raise_new("ValueError", "too many values to unpack (expected " + std::to_string(n) + ", got " + std::to_string(have) + ")");
            raise_new("ValueError", "too many values to unpack (expected " + std::to_string(n) + ")");
        }
        it = Ref{};                              // Py_DECREF(it) before the values are stored
        for (std::size_t i = 0; i < n; ++i) targets[i] = std::move(items[i]);
        items.clear();
        return;
    }
    std::size_t before = static_cast<std::size_t>(star), after = n - before - 1;
    if (items.size() < before + after)
        raise_new("ValueError", "not enough values to unpack (expected at least " + std::to_string(before + after) +
                                    ", got " + std::to_string(items.size()) + ")");
    it = Ref{};
    for (std::size_t i = 0; i < before; ++i) targets[i] = std::move(items[i]);
    auto* middle = new List;
    targets[before] = own(middle);
    middle->items.reserve(items.size() - before - after);
    for (std::size_t i = before; i < items.size() - after; ++i) middle->items.push_back(items[i].release());
    for (std::size_t i = 0; i < after; ++i) targets[before + 1 + i] = std::move(items[items.size() - after + i]);
    items.clear();                               // all handed on: nothing is left to let go of
}

// ---- displays ----
Ref build_list(std::initializer_list<Obj> items) { return list_new(items); }
Ref build_tuple(std::initializer_list<Obj> items) { return tuple_new(items); }
// BUILD_MAP (_PyDict_FromItems): the dict made presized for the number of pairs, as dict_new_presized does it: more than
// five, a table for that many entries (at most 2**17 slots), so a display that names one key many times has the pairs'
// table, not its entries' (review A59, RL-1214; C-6-33)
Ref build_map(std::initializer_list<Obj> keys, std::initializer_list<Obj> values) {
    Ref d = dict_new();
    if (const std::size_t n = values.size(); n > 5) {
        auto* made = static_cast<Dict*>(d.get().object());
        const bool general = !std::all_of(keys.begin(), keys.end(), detail::is_exact_str_key);
        if (n > (std::size_t{1} << 17) * 2 / 3) detail::rebuild(made, std::size_t{1} << 17, general);
        else dict_resize_estimate(made, n, general);
    }
    auto k = keys.begin();
    for (Obj v : values) dict_set(static_cast<Dict*>(d.get().object()), *k++, v);
    return d;
}
Ref build_map_at(DictShape* shape, std::initializer_list<Obj> keys, std::initializer_list<Obj> values) {
    const DictShape::Table* table = shape->table;
    if (table == nullptr) [[unlikely]] {
        Ref d = build_map(keys, values);
        if (!std::exchange(shape->ran, true)) return d;
        auto* made = static_cast<Dict*>(d.get().object());
        auto* kept = new DictShape::Table;
        for (const auto& e : made->entries) kept->hashes.push_back(e.hash);
        kept->indices = made->indices;
        shape->table = kept;
        return d;
    }
    Ref d = dict_new();
    auto* made = static_cast<Dict*>(d.get().object());
    const std::size_t n = keys.size();
    made->entries.reserve(n);
    made->indices = table->indices;
    const Obj *k = keys.begin(), *v = values.begin();
    for (std::size_t i = 0; i < n; ++i) {
        incref(k[i]);
        incref(v[i]);
        made->entries.push_back({table->hashes[i], k[i], v[i]});
    }
    made->used = n;
    ++made->version;
    ++made->layout;
    return d;
}
namespace {
// the (key, value) pairs of a mapping: a dict's entries, else keys() and __getitem__
template <class F>
void each_item(Obj mapping, F f) {
    if (is_kind(mapping, Kind::Dict) && !overridden(mapping, "__iter__")) {
        auto* d = static_cast<Dict*>(mapping.object());
        std::vector<std::pair<Ref, Ref>> items;
        for (auto& e : d->entries) if (!e.key.is_unset()) items.emplace_back(Ref::share(e.key), Ref::share(e.value));
        for (auto& [k, v] : items) f(k.get(), v.get());
        return;
    }
    // PyMapping_Keys (method_output_as_list), then dict_merge's loop. What keys() returned is used as it is when it is an
    // exact list, and read live, by index, so a list that changes under the loop is seen; of anything else an iterator is
    // taken and PySequence_List of that iterator made (which asks it for an iterator again, and for its hint), and the
    // iterator is let go of before the first lookup. Each turn lets go of the key and then of the value; a lookup that
    // fails lets go of the list before the key (review A36, RL-808)
    struct Merge {
        Ref keys, key, value;
        bool storing = false;
        ~Merge() {
            if (!storing) keys = Ref{};
            key = Ref{};
            value = Ref{};
        }
    };
    Merge merge;
    merge.keys = invoke(getattr(mapping, BELLA_NAME("keys")).get(), {});
    if (!is_exact_list(merge.keys.get())) {
        Ref it;
        try {                                            // method_output_as_list
            it = iter(merge.keys.get());
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
            raise_new("TypeError", fully_qualified_name(type_of(mapping)) + ".keys() must return an iterable, not " +
                                       fully_qualified_name(type_of(merge.keys.get())));
        }
        merge.keys = Ref{};
        Ref made = list_new({});
        list_extend(made.get(), it.get());
        it = Ref{};
        merge.keys = std::move(made);
    }
    auto* listed = static_cast<List*>(merge.keys.get().object());
    for (std::size_t i = 0; i < listed->items.size(); ++i) {
        merge.key = Ref::share(listed->items[i]);
        merge.value = getitem(mapping, merge.key.get());
        merge.storing = true;
        f(merge.key.get(), merge.value.get());
        merge.storing = false;
        merge.key = Ref{};
        merge.value = Ref{};
    }
}
std::string callable_name(Obj func) {            // _PyObject_FunctionStr
    if (is_kind(func, Kind::Builtin)) return static_cast<Builtin*>(func.object())->name + "()";
    Ref qualname = optional_getattr(func, BELLA_NAME("__qualname__"));
    if (qualname.get().is_unset()) return name_arg(str_of(func).get())->text;
    std::string q = name_arg(str_of(qualname.get()).get())->text;
    Ref module = optional_getattr(func, BELLA_NAME("__module__"));
    if (!module.get().is_unset() && module.get() != None()) {
        const Str* m = as_str(module.get());
        if (m == nullptr || m->text != "builtins") return name_arg(str_of(module.get()).get())->text + "." + q + "()";
    }
    return q + "()";
}
}  // namespace

// dict.copy() (copy_lock_held): an empty dict's copy is new; a split dict's shares its keys; a
// combined one at most a third deleted is cloned, table and all; any other is merged into a new
// dict, which compacts it. Only the merge compares keys.
Ref frozendict_copy(Obj v) {
    Ref out = dict_copy(static_cast<Dict*>(v.object()));
    out.get().object()->cls = types().frozendict;
    out.get().object()->flags |= FROZEN_DICT;
    return out;
}
Ref dict_copy(Dict* d) {
    Ref out = dict_new();
    auto* to = static_cast<Dict*>(out.get().object());
    if (d->used == 0) return out;                  // copy_lock_held: an empty one before anything is asked (review F17 #18)
    if (!d->split && overridden(Obj::of(d), "__iter__")) {   // a subclass's own iteration: merged through keys()
        each_item(Obj::of(d), [&](Obj k, Obj v) { dict_set(to, k, v); });
        return out;
    }
    if (d->split || d->used >= d->entries.size() * 2 / 3) {
        dict_clone_into(to, d);
        return out;
    }
    dict_merge_dict(to, d);
    return out;
}

// dict_dict_merge with override (DICT_UPDATE, dict.update): into an empty dict, a clean other
// (no deleted entries, at the smallest size or more than half its usable entries in use) is
// cloned; otherwise one resize first, then each entry inserted with its stored hash, in order. An
// insert that changes other's size fails, as CPython says.
void dict_merge_dict(Dict* mp, Dict* other) {
    if (other == mp || other->used == 0) return;
    if (mp->used == 0 && !mp->split && !other->split && other->used == other->entries.size() &&
        (other->indices.size() == 8 || (other->indices.size() / 2) * 2 / 3 < other->used)) {
        dict_clone_into(mp, other);                  // mp holds no entry: nothing to release
        return;
    }
    if (dict_usable(mp) < other->used) dict_resize_estimate(mp, mp->used + other->used, other->general);
    std::size_t orig = other->used;
    for (std::size_t pos = 0; pos < other->entries.size(); ++pos) {   // _PyDict_Next over the live table
        const auto& e = other->entries[pos];
        if (e.key.is_unset()) continue;
        std::int64_t hash = e.hash;
        Ref k = Ref::share(e.key), v = Ref::share(e.value);
        dict_set_hashed(mp, k.get(), hash, v.get());
        if (orig != other->used) raise_new("RuntimeError", "dict mutated during update");
    }
}

void dict_update(Obj target, Obj mapping) {
    auto* d = static_cast<Dict*>(target.object());
    if (is_kind(mapping, Kind::Dict) && !overridden(mapping, "__iter__")) {   // dict_merge's fast path (A9-15)
        dict_merge_dict(d, static_cast<Dict*>(mapping.object()));
        return;
    }
    if (type_lookup(type_of(mapping), BELLA_NAME("keys")).is_unset())
        raise_new("TypeError", "'" + fully_qualified_name(type_of(mapping)) + "' object is not a mapping");   // DICT_UPDATE's %T
    each_item(mapping, [&](Obj k, Obj v) { dict_set(d, k, v); });
}

void dict_merge(Obj target, Obj mapping, Obj func) {
    if (!is_kind(mapping, Kind::Dict) && type_lookup(type_of(mapping), BELLA_NAME("keys")).is_unset())
        raise_new("TypeError", callable_name(func) + " argument after ** must be a mapping, not " + fully_qualified_name(type_of(mapping)));
    auto* d = static_cast<Dict*>(target.object());
    each_item(mapping, [&](Obj k, Obj v) {
        const Str* name = as_str(k);
        if (name == nullptr) raise_new("TypeError", "keywords must be strings");
        if (!is_exact_str(k)) throw NotImplemented("a subclass of str as a keyword's name (CPython has it; the runtime does not yet)");
        if (!dict_get(d, k).is_unset())
            raise_new("TypeError", callable_name(func) + " got multiple values for keyword argument '" + name->text + "'");
        dict_set(d, k, v);
    });
}

void list_append(Obj list, Obj value) {          // _PyList_AppendTakeRef: a growth that fails leaves the item's count as it was (RL-1356)
    static_cast<List*>(list.object())->items.push_back(value);
    incref(value);
}
// PyObject_LengthHint, for the generic extend (list(x), tuple(x)): __len__ (a TypeError from it
// set aside), else __length_hint__ (a TypeError or NotImplemented: no hint); only an object of a
// Python class can tell it was asked, so only such objects are, and the built-in iterator that
// passes the question on to one: iter_len (Objects/iterobject.c), the old protocol's iterator over a
// sequence it has not yet exhausted, asks the sequence's length when its type has one (the starred
// rest of an unpacking is the list the iterator extends)
std::int64_t length_hint(Obj v) {
    // A range too long for a Py_ssize_t has no len(), and that OverflowError is the hint's (range_length, and
    // longrangeiter_len through PyLong_AsSsize_t): list(range(2**63)) fails at once and does not start (RL-470)
    auto too_long = [](Obj length) {
        std::int64_t n;
        if (!int_fits_i64(length, n)) raise_new("OverflowError", "Python int too large to convert to C ssize_t");
        return n;
    };
    if (is_kind(v, Kind::Range)) {
        Ref length = range_length_big(v);
        return too_long(length.get());
    }
    if (is_kind(v, Kind::Iterator)) {
        auto* it = static_cast<Iterator*>(v.object());
        if (it->of == Iterator::LongRangeIt && !it->seq.is_unset()) return too_long(static_cast<List*>(it->seq.object())->items[2]);
        if (it->of == Iterator::RangeIt && !it->seq.is_unset())    // rangeiter_len: what is left of it
            return std::max<std::int64_t>(0, static_cast<Range*>(it->seq.object())->length - it->pos);
        if (it->of != Iterator::SeqIt || it->seq.is_unset()) return -1;   // what is left of an object in memory: no more than it
        Ref seq = Ref::share(it->seq);            // the sequence's own length: PySequence_Size, whose TypeError is no hint
        v = seq.get();
        if ((!is_heap_obj(v) && !is_subclass_instance(v)) || type_lookup(type_of(v), BELLA_NAME("__len__")).is_unset()) return -1;
        try {
            Ref r = call_special(v, "__len__", {});
            return std::max<std::int64_t>(0, length_value(r.get()) - it->pos);   // iter_len: the place after the length was asked (RL-1308)
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        }
        return -1;
    }
    // reversed_len asks its sequence for its length, even when the iterator itself is the exact native type.
    if (!is_kind(v, Kind::Reversed) && !is_heap_obj(v) && !is_subclass_instance(v)) return -1;
    if (!type_lookup(type_of(v), BELLA_NAME("__len__")).is_unset()) {
        try {
            Ref r = call_special(v, "__len__", {});
            return length_value(r.get());
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        }
    }
    Obj special = type_lookup(type_of(v), BELLA_NAME("__length_hint__"));
    if (special.is_unset()) return -1;
    Ref bound = descr_get(special, v, Obj::of(type_of(v)));   // _PyObject_LookupSpecial: what a descriptor raises goes on (RL-1309)
    Ref r;
    try {
        r = invoke(bound.get(), Args{});
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        return -1;
    }
    if (r.get() == Obj::of(NOTIMPLEMENTED)) return -1;
    std::int64_t n;
    if (is_int(r.get()) && !int_fits_i64(r.get(), n)) raise_new("OverflowError", "Python int too large to convert to C ssize_t");
    if (!int_fits_i64(r.get(), n))
        raise_new("TypeError", fully_qualified_name(type_of(v)) + ".__length_hint__() must return an int, not " +
                                   fully_qualified_name(type_of(r.get())));
    if (n < 0) raise_new("ValueError", fully_qualified_name(type_of(v)) + ".__length_hint__() must return a non-negative int");
    return n;
}

// LIST_EXTEND ([*x], (*x,)): iter()'s TypeError is reworded for an object with neither __iter__ nor
// a sequence's __getitem__
void list_extend_star(Obj list, Obj value) {
    try {
        list_extend(list, value);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
        if (is_kind(value, Kind::Iterator) || !type_lookup(type_of(value), BELLA_NAME("__iter__")).is_unset() || has_sq_item(value))
            rethrow(e);
        raise_new("TypeError", "Value after * must be an iterable, not " + name_cut(type_of(value)->name, 200));
    }
}

namespace {
// What PySequence_Tuple holds while it reads: the iterator and the items so far. When the iterator fails, the first eight
// items are in a buffer, which the C lets go of after the iterator and from the last; with more it has a list, which goes
// (from the last) before the iterator (review A36, RL-804, RL-821)
struct PartialTuple {
    Ref it;
    std::vector<Ref> items;
    ~PartialTuple() {
        if (items.size() < 8) it = Ref{};
        while (!items.empty()) items.pop_back();
    }
};
}  // namespace
Ref sequence_tuple(Obj v) {                      // PySequence_Tuple: the iterator's items, with no length hint (3.15)
    if (is_exact_tuple(v)) return Ref::share(v);
    PartialTuple partial;
    partial.it = iter(v);
    for (;;) {
        Ref item = for_next(partial.it.get());
        if (is_end(item)) break;
        partial.items.push_back(std::move(item));
    }
    partial.it = Ref{};
    std::vector<Obj> items;
    items.reserve(partial.items.size());
    for (Ref& item : partial.items) items.push_back(item.release());
    partial.items.clear();
    return tuple_steal(std::move(items));
}
void list_extend(Obj list, Obj value) {
    if (list == value) {                          // _list_extend: a.extend(a) and a += a repeat the list (G9 2.2)
        auto& items = static_cast<List*>(list.object())->items;
        std::size_t n = items.size();
        items.reserve(2 * n);
        for (std::size_t i = 0; i < n; ++i) {
            Obj v = items[i];
            incref(v);
            items.push_back(v);
        }
        return;
    }
    Ref it = iter(value);
    const IterNext pull = iternext_slot(it.get());   // list_extend_iter_lock_held: even the hint can change the slot
    const std::int64_t hint = length_hint(value);
    auto& items = static_cast<List*>(list.object())->items;
    make_room(items, hint);                          // before an item is taken
    for (;;) {
        Ref v = pull.advance(it.get());
        if (is_end(v)) break;
        items.push_back(v.get());                // a length hint can be too small; the count is given over once it is in
        v.release();
    }
    if (hint > 0 && items.capacity() > items.size() + 16 && items.capacity() > 2 * items.size()) items.shrink_to_fit();   // a hint that said too much
}
Ref list_to_tuple(Obj list) {
    return tuple_copy(static_cast<List*>(list.object())->items);
}
Ref make_cell(Obj value) {
    auto* c = new Cell;
    incref(value);
    c->value = value;
    return own(c);
}

}  // namespace bella
