// The iterating builtins CPython writes in C (Python/bltinmodule.c), in C++ as the C has them: min and max (min_max), sum
// (builtin_sum_impl), any and all (D13, the author's A of 2026-12-06: what a prelude stands for moves to C++ where it can).
// Each keeps the C's text: its arguments' checks in their order, its stages, and the order in which it lets go of what it
// holds, on the way out and on an error (a finaliser sees that order).
#include <cmath>
#include <cstdint>
#include <limits>
#include <string>
#include <utility>

#include "bella/runtime.hpp"

namespace bella {
namespace {

bool exact_int(Obj v) { return v.is_small() || is_kind(v, Kind::BigInt); }   // PyLong_CheckExact

// min_max (3.13 on): the positional arguments walked in place, an iterator only for a single one
Ref min_max(Args a, CmpOp op) {
    const std::string name = op == CmpOp::Lt ? "min" : "max";
    if (a.npos == 0) raise_new("TypeError", name + " expected at least 1 argument, got 0");
    Obj keyfunc, defaultval;
    if (a.nkw > 2)                               // _PyArg_ParseStackAndKeywords("|$OO"): the count first, its parser given no positional
        raise_new("TypeError", name + "() takes at most 2 keyword arguments (" + std::to_string(a.nkw) + " given)");
    for (std::size_t i = 0; i < a.nkw; ++i) {    // then the first keyword it does not know
        const std::string& k = a.kwnames[i]->text;
        if (k == "key") keyfunc = a.kw(i);
        else if (k == "default") defaultval = a.kw(i);
        else unexpected_keyword(name + "()", a.kwnames[i], {"key", "default"});
    }
    const bool positional = a.npos > 1;
    if (positional && !defaultval.is_unset())
        raise_new("TypeError", "Cannot specify a default for " + name + "() with multiple positional arguments");
    Ref it;
    if (!positional) it = iter(a.pos(0));
    if (keyfunc == None()) keyfunc = Obj{};
    Ref maxitem, maxval, item, val;              // the result, the value it was chosen by; the turn's item and value
    std::size_t next = 0;
    try {
        while (true) {
            if (it.get().is_unset()) {
                if (next == a.npos) break;
                item = Ref::share(a.pos(next++));
            } else {
                item = for_next(it.get());
                if (is_end(item)) break;
            }
            val = keyfunc.is_unset() ? item : invoke(keyfunc, {item.get()});
            if (maxval.get().is_unset()) {
                maxitem = std::move(item);
                maxval = std::move(val);
                continue;
            }
            bool better;
            {                                    // PyObject_RichCompareBool: the result let go of once its truth is known
                Ref r = compare(op, val.get(), maxval.get());
                better = truth(r.get());
            }
            if (better) {
                maxval = Ref{};                  // Py_DECREF(maxval); Py_DECREF(maxitem)
                maxitem = Ref{};
                maxval = std::move(val);
                maxitem = std::move(item);
            } else {
                item = Ref{};                    // Py_DECREF(item); Py_DECREF(val)
                val = Ref{};
            }
        }
    } catch (...) {                              // Fail_it_item_and_val, Fail_it_item, Fail_it: what is held, in that order
        val = Ref{};
        item = Ref{};
        maxval = Ref{};
        maxitem = Ref{};
        it = Ref{};
        throw;
    }
    if (maxval.get().is_unset()) {
        if (defaultval.is_unset()) raise_new("ValueError", name + "() iterable argument is empty");   // then Py_XDECREF(it)
        maxitem = Ref::share(defaultval);
    } else {
        maxval = Ref{};
    }
    it = Ref{};
    return maxitem;
}

Ref b_min(Obj, Args a) { return min_max(a, CmpOp::Lt); }
Ref b_max(Obj, Args a) { return min_max(a, CmpOp::Gt); }

// CompensatedSum: Neumaier's improved Kahan-Babuska summation
struct Compensated {
    double hi = 0.0, lo = 0.0;
    void add(double x) {                         // cs_add
        double t = hi + x;
        if (std::fabs(hi) >= std::fabs(x)) lo += (hi - t) + x;
        else lo += (x - t) + hi;
        hi = t;
    }
    double value() const { return lo != 0.0 && std::isfinite(lo) ? hi + lo : hi; }   // cs_to_double: a negative zero and an infinity survive
};

// PyNumber_Add(result, item), then Py_DECREF(result) and Py_DECREF(item), on success and on an error alike; `iter` let go of
// after them when it failed
void add_into(Ref& result, Ref& item, Ref& iter) {
    Ref temp;
    try {
        temp = binary(BinOp::Add, result.get(), item.get());
    } catch (...) {
        result = Ref{};
        item = Ref{};
        iter = Ref{};
        throw;
    }
    result = Ref{};
    item = Ref{};
    result = std::move(temp);
}

Ref sum_impl(Obj iterable, Obj start) {           // builtin_sum_impl
    Ref iter_ref = iter(iterable);
    Ref result;
    if (start.is_unset()) {
        result = int_from_i64(0);
    } else {
        if (is_kind(start, Kind::Str)) raise_new("TypeError", "sum() can't sum strings [use ''.join(seq) instead]");
        if (is_kind(start, Kind::Bytes)) raise_new("TypeError", "sum() can't sum bytes [use b''.join(seq) instead]");
        if (is_kind(start, Kind::ByteArray)) raise_new("TypeError", "sum() can't sum bytearray [use b''.join(seq) instead]");
        result = Ref::share(start);
    }
    // Sums kept in C while the items are of one kind; what ends a stage hands the next one its result
    if (exact_int(result.get())) {
        std::int64_t i_result = 0;
        if (int_fits_i64(result.get(), i_result)) result = Ref{};   // else it has overflowed: no loop
        while (result.get().is_unset()) {
            Ref item = for_next(iter_ref.get());
            if (is_end(item)) {
                iter_ref = Ref{};
                return int_from_i64(i_result);
            }
            if (exact_int(item.get()) || is_kind(item.get(), Kind::Bool)) {
                std::int64_t b = 0;
                if (int_fits_i64(item.get(), b) &&
                    (i_result >= 0 ? b <= std::numeric_limits<std::int64_t>::max() - i_result
                                   : b >= std::numeric_limits<std::int64_t>::min() - i_result)) {
                    i_result += b;
                    continue;                    // Py_DECREF(item)
                }
            }
            result = int_from_i64(i_result);     // overflowed, or no int: real objects again, and the general addition
            add_into(result, item, iter_ref);
        }
    }
    if (is_kind(result.get(), Kind::Float)) {    // PyFloat_CheckExact
        Compensated re;
        re.hi = float_value(result.get());
        result = Ref{};
        while (result.get().is_unset()) {
            Ref item = for_next(iter_ref.get());
            if (is_end(item)) {
                iter_ref = Ref{};
                return float_ref(re.value());
            }
            if (is_kind(item.get(), Kind::Float)) {
                re.add(float_value(item.get()));
                continue;
            }
            if (is_int(item.get())) {            // PyLong_AsDouble: its OverflowError lets go of the item, then of the iterator
                re.add(int_as_double(item.get()));
                continue;
            }
            result = float_ref(re.value());
            add_into(result, item, iter_ref);
        }
    }
    if (is_kind(result.get(), Kind::Complex)) {  // PyComplex_CheckExact
        const auto* z = static_cast<const Complex*>(result.get().object());
        Compensated re, im;
        re.hi = z->real;
        im.hi = z->imag;
        result = Ref{};
        while (result.get().is_unset()) {
            Ref item = for_next(iter_ref.get());
            if (is_end(item)) {
                iter_ref = Ref{};
                return complex_ref(re.value(), im.value());
            }
            if (is_kind(item.get(), Kind::Complex)) {
                const auto* w = static_cast<const Complex*>(item.get().object());
                re.add(w->real);
                im.add(w->imag);
                continue;
            }
            if (is_int(item.get())) {
                re.add(int_as_double(item.get()));
                continue;
            }
            if (is_float(item.get())) {          // PyFloat_Check: a subclass's own value
                re.add(float_value(item.get()));
                continue;
            }
            result = complex_ref(re.value(), im.value());
            add_into(result, item, iter_ref);
        }
    }
    while (true) {
        Ref item;
        try {
            item = for_next(iter_ref.get());
        } catch (...) {                          // Py_SETREF(result, NULL), then Py_DECREF(iter)
            result = Ref{};
            iter_ref = Ref{};
            throw;
        }
        if (is_end(item)) break;
        add_into(result, item, iter_ref);        // PyNumber_Add, never the in-place one (bpo-18305)
    }
    iter_ref = Ref{};
    return result;
}

Ref b_sum(Obj, Args a) {                         // sum(iterable, /, start=0): the clinic, then builtin_sum_impl
    if (a.nkw == 0 && a.npos >= 1 && a.npos <= 2)   // _PyArg_UnpackKeywords's macro: no keyword and the count in range
        return sum_impl(a.pos(0), a.npos == 2 ? a.pos(1) : Obj{});
    if (a.nkw == 1 && a.npos == 1 && a.kwnames[0]->text == "start")   // what the parser makes of it, having nothing to refuse
        return sum_impl(a.pos(0), a.kw(0));
    // the rest: the parser's own errors, in its order, from the runtime's _PyArg_UnpackKeywords
    static const Obj absent = list_new({}).release();
    Ref kwds = dict_new();
    for (std::size_t i = 0; i < a.nkw; ++i) dict_set(static_cast<Dict*>(kwds.get().object()), Obj::of(a.kwnames[i]), a.kw(i));
    Ref args = tuple_copy(std::span<const Obj>(a.data, a.npos));
    Ref fname = str_new("sum"), empty = str_new(""), start_name = str_new("start");
    Ref names = tuple_new({empty.get(), start_name.get()});
    Obj argv[] = {fname.get(), names.get(), Obj::small(1), Obj::small(1), Obj::small(2), Obj::small(0), args.get(), kwds.get(), absent};
    Ref got = i_unpack_keywords(Obj{}, Args{argv, 9});
    const auto& items = static_cast<List*>(got.get().object())->items;
    return sum_impl(items[0], items[1] == absent ? Obj{} : items[1]);
}

Ref any_all(Args a, const char* name, bool any) {   // builtin_any, builtin_all
    onearg(a, name);
    Ref it = iter(a.pos(0));
    while (true) {
        Ref item = for_next(it.get());           // the iterator's error: it is let go of, then the error goes on
        if (is_end(item)) break;
        bool cmp = truth(item.get());            // PyObject_IsTrue(item); Py_DECREF(item)
        item = Ref{};
        if (cmp == any) {
            it = Ref{};
            return Ref::steal(boolean(any));
        }
    }
    it = Ref{};
    return Ref::steal(boolean(!any));
}

Ref b_any(Obj, Args a) { return any_all(a, "any", true); }
Ref b_all(Obj, Args a) { return any_all(a, "all", false); }

}  // namespace

void put_iterating_builtins(Dict* d) {          // make_builtins' put_builtin, for these
    for (auto [name, fn] : {std::pair<const char*, NativeFn>{"min", b_min}, {"max", b_max}, {"sum", b_sum}, {"any", b_any}, {"all", b_all}}) {
        Ref b = own(new Builtin(name, fn));
        dict_set(d, Obj::of(intern(name)), b.get());
    }
}

}  // namespace bella
