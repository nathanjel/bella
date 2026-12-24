// The iterating builtins CPython writes in C (Python/bltinmodule.c, Objects/enumobject.c), in C++ as the C has them: min and max
// (min_max), sum (builtin_sum_impl), any and all (D13, the author's A of 2026-12-06: what a prelude stands for moves to C++ where
// it can), and the iterator types (D14, its layout the author's A: native kinds, as CPython's structs).
// Each keeps the C's text: its arguments' checks in their order, its stages, and the order in which it lets go of what it
// holds, on the way out and on an error (a finaliser sees that order).
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <span>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "bella/runtime.hpp"

namespace bella {

std::size_t own_size(Obj v);                     // runtime/src/sizes.cpp

Obj absent() {                                   // what clinic_unpack gives for an optional parameter not given
    static const Obj marker = list_new({}).release();
    return marker;
}
// The clinic's _PyArg_UnpackKeywords (the runtime's, imports.cpp): the values by place, absent() for one not given; its
// errors in its order. `names` are the parameters' ("" for a positional-only one)
Ref clinic_unpack(const char* fname, std::initializer_list<const char*> names, int posonly, int minpos, int maxpos, Args a) {
    Ref kwds = dict_new();
    for (std::size_t i = 0; i < a.nkw; ++i) dict_set(static_cast<Dict*>(kwds.get().object()), Obj::of(a.kwnames[i]), a.kw(i));
    Ref args = tuple_copy(std::span<const Obj>(a.data, a.npos));
    std::vector<Ref> held;
    std::vector<Obj> name_objs;
    for (const char* n : names) {
        held.push_back(str_new(n));
        name_objs.push_back(held.back().get());
    }
    Ref name_tuple = tuple_copy(name_objs);
    Ref function = str_new(fname);
    Obj argv[] = {function.get(), name_tuple.get(), Obj::small(posonly), Obj::small(minpos), Obj::small(maxpos), Obj::small(0),
                  args.get(), kwds.get(), absent()};
    return i_unpack_keywords(Obj{}, Args{argv, 9});
}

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

// A list's or a tuple's own iterator that stands at an item: its items as they lie now, and where it stands. `sum` adds the
// items that are plain numbers there (C-3-119): between two steps of such an iterator nothing of the program's runs when the
// item is an immediate int, a bool or a float in the word (no `__add__`, no death: the list holds each), so the steps taken
// in one go leave the iterator where the same steps taken one by one leave it, and the first item that is anything else, or
// the end, is the iterator's own step again (`for_next`), with the list as it is then
struct Standing {
    Iterator* it = nullptr;
    const std::vector<Obj>* items = nullptr;
};
Standing standing_at(Obj iter) {
    if (!is_kind(iter, Kind::Iterator)) return {};
    auto* it = static_cast<Iterator*>(iter.object());
    if (it->seq.is_unset() || it->pos < 0) return {};
    if (it->of == Iterator::ListIt) return {it, &static_cast<List*>(it->seq.object())->items};
    if (it->of == Iterator::TupleIt) return {it, &static_cast<Tuple*>(it->seq.object())->items};
    return {};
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
        const Obj yes = boolean(true), no = boolean(false);
        while (result.get().is_unset()) {
            if (const Standing at = standing_at(iter_ref.get()); at.it != nullptr) {
                auto i = static_cast<std::size_t>(at.it->pos);
                for (const std::size_t n = at.items->size(); i < n; ++i) {
                    const Obj v = (*at.items)[i];
                    std::int64_t b = 0;
                    if (v.is_small()) b = v.small_value();
                    else if (v == yes) b = 1;
                    else if (v != no) break;
                    if (__builtin_add_overflow(i_result, b, &b)) break;   // the step below finds it again, and leaves this loop
                    i_result = b;
                }
                at.it->pos = static_cast<std::int64_t>(i);
            }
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
            if (const Standing at = standing_at(iter_ref.get()); at.it != nullptr) {
                auto i = static_cast<std::size_t>(at.it->pos);
                for (const std::size_t n = at.items->size(); i < n; ++i) {
                    const Obj v = (*at.items)[i];
                    if (v.is_float_word()) re.add(v.word_float());
                    else if (v.is_small()) re.add(static_cast<double>(v.small_value()));   // PyLong_AsDouble of a word's int
                    else break;
                }
                at.it->pos = static_cast<std::int64_t>(i);
            }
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
    // the rest: the parser's own errors, in its order
    Ref got = clinic_unpack("sum", {"", "start"}, 1, 1, 2, a);
    const auto& items = static_cast<List*>(got.get().object())->items;
    return sum_impl(items[0], items[1] == absent() ? Obj{} : items[1]);
}

Ref any_all(Args a, const char* name, bool any) {   // builtin_any, builtin_all
    onearg(a, name);
    Ref it = iter(a.pos(0));
    const IterNext pull = iternext_slot(it.get());   // builtin_any and builtin_all save tp_iternext before the first item
    while (true) {
        Ref item = pull.advance(it.get());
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


// ---- enumerate (Objects/enumobject.c), zip, map and filter (Python/bltinmodule.c) as the C has them (D14, the author's A of
// 2026-12-06): each type's tp_new and vectorcall, its tp_iternext, its methods and its dealloc. An object of a program's
// subclass of one keeps that class's storage in the struct (Extensible), which the header lets go of first ----

constexpr std::int64_t ssize_max = std::numeric_limits<std::int64_t>::max();   // PY_SSIZE_T_MAX

Tuple* as_tuple(Obj v) { return static_cast<Tuple*>(v.object()); }
bool is_stop_iteration(const PyError& e) { return isinstance(e.exc.get(), exception_class("StopIteration")); }

// A tuple of n places, none filled (PyTuple_New): what is put in it is its own, and its death lets go of the places filled
Ref new_tuple_of(std::size_t n) {
    std::vector<Obj> holes(n);
    return tuple_copy(holes);
}

// -- callable_iterator (Objects/iterobject.c) --
void calliter_clear(CallableIteratorObject* it) {
    decref(std::exchange(it->callable, Obj{}));
    decref(std::exchange(it->sentinel, Obj{}));
}

Ref calliter_next(CallableIteratorObject* it) {
    if (it->callable.is_unset()) return Ref{};
    check_native_stack(" while getting the next item of a callable_iterator");
    Ref result;
    try {
        result = invoke(Ref::share(it->callable).get(), {});
    } catch (const PyError& e) {
        if (!is_stop_iteration(e)) rethrow(e);
    }                                            // PyErr_Clear before either field goes
    if (!is_end(result)) {
        if (it->sentinel.is_unset()) return Ref{};   // a recursive next exhausted it
        // PyObject_RichCompareBool. A comparison's own StopIteration goes through and leaves the iterator live.
        if (it->sentinel != result.get()) {
            Ref equal = compare(CmpOp::Eq, Ref::share(it->sentinel).get(), result.get());
            if (!truth(equal.get())) return result;
        }
    }
    calliter_clear(it);
    return Ref{};                                // result goes last
}

Ref calliter_reduce(Obj self, Args a) {
    noargs(a, "callable_iterator.__reduce__");
    Ref by = eval_builtin(BELLA_NAME("iter"));
    auto* it = static_cast<CallableIteratorObject*>(self.object());
    Ref args = it->callable.is_unset() ? tuple_new({tuple_new({}).get()}) : tuple_new({it->callable, it->sentinel});
    return tuple_new({by.get(), args.get()});
}

// -- reversed (Objects/enumobject.c) --
std::int64_t reversed_size(Obj seq) {
    if (seq.is_unset()) raise_new("SystemError", "null argument to internal routine");
    Ref held = Ref::share(seq);
    return length_value(i_sequence_size(Obj{}, Args{&seq, 1}).get());
}

Ref reversed_from(ClassObject* type, Args a) {
    if (a.nkw != 0 && (type == types().reversed_ || tp_init_is(type, types().reversed_)))
        raise_new("TypeError", "reversed() takes no keyword arguments");
    if (a.npos != 1) raise_new("TypeError", "reversed expected 1 argument, got " + std::to_string(a.npos));
    Obj seq = a.pos(0);
    const Str* name = BELLA_NAME("__reversed__");
    Obj found = type_lookup(type_of(seq), name);
    if (!found.is_unset()) {
        Ref method = bind_found(found, seq, Obj::of(type_of(seq)));
        if (method.get() != None()) return invoke(method.get(), {});
    } else {
        refuse_absent_attribute(seq, name);
        if (is_sequence(seq)) {
            std::int64_t n = reversed_size(seq);   // before tp_alloc, even for a subclass with a finaliser
            auto* ro = new ReversedObject(type);
            ro->index = n - 1;
            incref(seq);
            ro->seq = seq;
            return own(ro);
        }
    }
    raise_new("TypeError", "'" + name_cut(type_of(seq)->name, 200) + "' object is not reversible");
}

Ref reversed_vectorcall(Obj type, Args a) {
    return reversed_from(static_cast<ClassObject*>(type.object()), a);
}

Ref reversed_new(Obj self, Args a) {
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    return reversed_from(cls, Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
}

void reversed_clear(ReversedObject* ro) {
    ro->index = -1;
    decref(std::exchange(ro->seq, Obj{}));
}

Ref reversed_next(ReversedObject* ro) {
    const auto index = ro->index;
    if (index >= 0) {
        check_native_stack(" while getting the next item of a reversed object");
        try {
            // A recursive next can have cleared seq before the outer call stored its index.
            if (ro->seq.is_unset()) raise_new("SystemError", "null argument to internal routine");
            Ref item = sequence_item(Ref::share(ro->seq).get(), index);
            ro->index = index - 1;
            return item;
        } catch (const PyError& e) {
            if (!is_stop_iteration(e) && !isinstance(e.exc.get(), exception_class("IndexError"))) {
                reversed_clear(ro);
                rethrow(e);
            }
        }                                        // PyErr_Clear before Py_CLEAR(seq)
    }
    reversed_clear(ro);
    return Ref{};
}

Ref reversed_len(Obj self, Args a) {
    noargs(a, "reversed.__length_hint__");
    auto* ro = static_cast<ReversedObject*>(self.object());
    const auto position = ro->index + 1;         // snapshot before __len__ can re-enter
    return int_from_i64(position && reversed_size(ro->seq) >= position ? position : 0);
}

Ref reversed_reduce(Obj self, Args a) {
    noargs(a, "reversed.__reduce__");
    auto* ro = static_cast<ReversedObject*>(self.object());
    Obj cls = Obj::of(type_of(self));
    if (ro->index == -1) return tuple_new({cls, tuple_new({tuple_new({}).get()}).get()});
    if (ro->seq.is_unset()) raise_new("SystemError", "NULL object passed to Py_BuildValue");
    Ref args = tuple_new({ro->seq});
    return tuple_new({cls, args.get(), int_from_i64(ro->index).get()});
}

Ref reversed_setstate(Obj self, Args a) {
    onearg(a, "reversed.__setstate__");
    auto* ro = static_cast<ReversedObject*>(self.object());
    const auto index = ssize_state(a.pos(0));
    if (ro->index != -1) ro->index = std::clamp<std::int64_t>(index, -1, reversed_size(ro->seq) - 1);
    return none_ref();
}

// -- enumerate --
Ref enum_new_impl(ClassObject* type, Obj iterable, Obj start) {
    Ref made = own(new EnumerateObject(type));   // tp_alloc first: a failure below lets go of it (a subclass's finaliser sees it)
    auto* en = static_cast<EnumerateObject*>(made.get().object());
    if (!start.is_unset()) {
        Ref index = int_index_of(start);         // PyNumber_Index: an int
        std::int64_t at = 0;
        if (int_fits_i64(index.get(), at)) {     // PyLong_AsSsize_t
            en->index = at;
        } else {                                 // past a Py_ssize_t: the count is the int itself
            en->index = ssize_max;
            en->longindex = index.release();
        }
    }
    en->it = iter(iterable).release();
    en->result = tuple_new({None(), None()}).release();
    return made;
}

[[noreturn]] void invalid_keyword(Args a, std::size_t i) {   // check_keyword
    raise_new("TypeError", "'" + a.kwnames[i]->text + "' is an invalid keyword argument for enumerate()");
}

Ref enumerate_vectorcall(Obj type, Args a) {      // enumerate's own call, for the type itself
    auto* tp = static_cast<ClassObject*>(type.object());
    std::size_t nargs = a.npos, nkwargs = a.nkw;
    if (nargs + nkwargs == 2) {
        if (nkwargs == 1) {
            if (a.kwnames[0]->text != "start") invalid_keyword(a, 0);
        } else if (nkwargs == 2) {
            if (a.kwnames[0]->text == "start") {
                if (a.kwnames[1]->text != "iterable") invalid_keyword(a, 1);
                return enum_new_impl(tp, a.data[1], a.data[0]);
            }
            if (a.kwnames[0]->text != "iterable") invalid_keyword(a, 0);
            if (a.kwnames[1]->text != "start") invalid_keyword(a, 1);
        }
        return enum_new_impl(tp, a.data[0], a.data[1]);
    }
    if (nargs + nkwargs == 1) {
        if (nkwargs == 1 && a.kwnames[0]->text != "iterable") invalid_keyword(a, 0);
        return enum_new_impl(tp, a.data[0], Obj{});
    }
    if (nargs == 0) raise_new("TypeError", "enumerate() missing required argument 'iterable'");
    raise_new("TypeError", "enumerate() takes at most 2 arguments (" + std::to_string(nargs + nkwargs) + " given)");
}

Ref enumerate_new(Obj self, Args a) {             // tp_new_wrapper, then enum_new: the clinic's parser
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    Ref got = clinic_unpack("enumerate", {"iterable", "start"}, 0, 1, 2, Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
    const auto& items = static_cast<List*>(got.get().object())->items;
    return enum_new_impl(cls, items[0], items[1] == absent() ? Obj{} : items[1]);
}

// enumerate and pairwise: install both items before releasing either of the old ones, then forget the hash.
// The iterator keeps its own pair even when a caller still holds it and this step must give a new one.
Ref recycled_pair(Obj pair, Ref first, Ref second) {
    auto* result = as_tuple(pair);
    if (result->refs == 1) {
        Ref out = Ref::share(pair);
        Obj old_first = std::exchange(result->items[0], first.release());
        Obj old_second = std::exchange(result->items[1], second.release());
        decref(old_first);
        decref(old_second);
        result->hash = -1;
        return out;
    }
    return tuple_new({first.get(), second.get()});
}

Ref enum_next(EnumerateObject* en) {
    check_native_stack(" while getting the next item of an enumerate object");   // a chain nested deep: D-17's RecursionError (RL-1157)
    Ref next_item = iternext(en->it);
    if (is_end(next_item)) return Ref{};
    if (en->index == ssize_max) {                // enum_next_long: the count as an int, stepped up by one
        if (en->longindex.is_unset()) en->longindex = int_from_i64(ssize_max).release();
        Ref stepped_up = binary(BinOp::Add, en->longindex, Obj::small(1));   // PyNumber_Add(next_index, en->one); a failure keeps it
        Ref next_index = Ref::steal(std::exchange(en->longindex, stepped_up.release()));   // the old count, given
        return recycled_pair(en->result, std::move(next_index), std::move(next_item));
    }
    Ref next_index = int_from_i64(en->index);
    ++en->index;
    return recycled_pair(en->result, std::move(next_index), std::move(next_item));
}

Ref enum_reduce(Obj self, Args a) {
    noargs(a, "enumerate.__reduce__");
    auto* en = static_cast<EnumerateObject*>(self.object());
    Ref index = en->longindex.is_unset() ? int_from_i64(en->index) : Ref::share(en->longindex);
    Ref args = tuple_new({en->it, index.get()});
    return tuple_new({Obj::of(type_of(self)), args.get()});
}

// -- the keyword of zip and map: PyArg_ParseTupleAndKeywords(empty, kwds, "|$p:name", {"strict"}) --
bool strict_keyword(const std::string& name, Args a) {
    if (a.nkw == 0) return false;
    if (a.nkw > 1)
        raise_new("TypeError", name + "() takes at most 1 keyword argument (" + std::to_string(a.nkw) + " given)");
    if (a.kwnames[0]->text != "strict") unexpected_keyword(name + "()", a.kwnames[0], {"strict"});
    return truth(a.kw(0));                       // the converter p: PyObject_IsTrue
}

// zip_next's and map_next's `check`, once the iterator at i has ended with nothing raised (or its StopIteration cleared): a
// shorter one is a ValueError; at 0 every other one must end at its next step, each StopIteration cleared as it comes
void strict_check(const std::string& name, const std::vector<Obj>& its, std::size_t i) {
    if (i) {
        const char* plural = i == 1 ? " " : "s 1-";
        raise_new("ValueError", name + "() argument " + std::to_string(i + 1) + " is shorter than argument" + plural + std::to_string(i));
    }
    for (i = 1; i < its.size(); ++i) {
        Ref item;
        bool stopped = false;
        try {
            item = iternext(its[i]);
        } catch (const PyError& e) {
            if (!is_stop_iteration(e)) rethrow(e);   // next() on argument i raised an exception (not StopIteration)
            stopped = true;
        }
        if (!stopped && !is_end(item)) {
            item = Ref{};
            const char* plural = i == 1 ? " " : "s 1-";
            raise_new("ValueError", name + "() argument " + std::to_string(i + 1) + " is longer than argument" + plural + std::to_string(i));
        }
    }
}

// -- zip --
Ref zip_new_impl(ClassObject* type, Args a) {    // zip_new: its keyword, the iterators, the result holder, then the object
    bool strict = strict_keyword("zip", a);
    std::size_t tuplesize = a.npos;
    Ref ittuple = new_tuple_of(tuplesize);
    for (std::size_t i = 0; i < tuplesize; ++i) as_tuple(ittuple.get())->items[i] = iter(a.pos(i)).release();
    std::vector<Obj> nones(tuplesize, None());
    Ref result = tuple_copy(nones);
    auto* lz = new ZipObject(type);
    Ref made = own(lz);
    lz->iters = ittuple.release();
    lz->size = static_cast<std::int64_t>(tuplesize);
    lz->result = result.release();
    lz->strict = strict;
    return made;
}

Ref zip_call(Obj type, Args a) { return zip_new_impl(static_cast<ClassObject*>(type.object()), a); }   // type_call: zip_new, object_init

Ref zip_new(Obj self, Args a) {
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    return zip_new_impl(cls, Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
}

Ref zip_next(ZipObject* lz) {
    check_native_stack(" while getting the next item of a zip object");   // a chain nested deep: D-17's RecursionError (RL-1157)
    std::size_t tuplesize = static_cast<std::size_t>(lz->size);
    if (tuplesize == 0) return Ref{};
    const auto& its = as_tuple(lz->iters)->items;
    std::size_t i = 0;
    // zip_next drops the partial tuple before testing strict and clearing StopIteration.
    // The step or an item's finaliser may itself have changed strict via __setstate__.
    try {
        if (lz->result.object()->refs == 1) {        // its tuple again: each place given its new item as the item comes
            Ref result = Ref::share(lz->result);
            auto* t = as_tuple(result.get());
            for (; i < tuplesize; ++i) {
                Ref item = iternext(its[i]);
                if (is_end(item)) break;
                Obj olditem = std::exchange(t->items[i], item.release());
                decref(olditem);
            }
            if (i == tuplesize) {
                t->hash = -1;                        // _PyTuple_Recycle
                return result;
            }
        } else {
            Ref result = new_tuple_of(tuplesize);
            for (; i < tuplesize; ++i) {
                Ref item = iternext(its[i]);
                if (is_end(item)) break;
                as_tuple(result.get())->items[i] = item.release();
            }
            if (i == tuplesize) return result;
        }                                            // Py_DECREF(result): a new one goes, with the items it was given
        if (!lz->strict) return Ref{};
    } catch (const PyError& e) {
        if (!lz->strict || !is_stop_iteration(e)) rethrow(e);
    }
    strict_check("zip", its, i);
    return Ref{};                                // all are exhausted: no error
}

Ref zip_reduce(Obj self, Args a) {
    noargs(a, "zip.__reduce__");
    auto* lz = static_cast<ZipObject*>(self.object());
    if (lz->strict) return tuple_new({Obj::of(type_of(self)), lz->iters, boolean(true)});
    return tuple_new({Obj::of(type_of(self)), lz->iters});
}

Ref zip_setstate(Obj self, Args a) {
    onearg(a, "zip.__setstate__");
    bool strict = truth(a.pos(0));
    static_cast<ZipObject*>(self.object())->strict = strict;
    return none_ref();
}

// -- map --
Ref map_from(ClassObject* type, Obj func, std::span<const Obj> iterables, bool strict) {
    Ref iters = new_tuple_of(iterables.size());
    for (std::size_t i = 0; i < iterables.size(); ++i) as_tuple(iters.get())->items[i] = iter(iterables[i]).release();
    auto* lz = new MapObject(type);
    Ref made = own(lz);
    lz->iters = iters.release();
    incref(func);
    lz->func = func;
    lz->strict = strict;
    return made;
}

Ref map_new_impl(ClassObject* type, Args a) {    // map_new: its keyword first, then the count, the iterators, the object
    bool strict = strict_keyword("map", a);
    if (a.npos < 2) raise_new("TypeError", "map() must have at least two arguments.");
    return map_from(type, a.pos(0), std::span<const Obj>(a.data + 1, a.npos - 1), strict);
}

Ref map_vectorcall(Obj type, Args a) {
    if (a.nkw != 0) return type_call(static_cast<ClassObject*>(type.object()), a);   // to map_new, through the type's call
    if (a.npos < 2) raise_new("TypeError", "map() must have at least two arguments.");
    return map_from(static_cast<ClassObject*>(type.object()), a.pos(0), std::span<const Obj>(a.data + 1, a.npos - 1), false);
}

Ref map_new(Obj self, Args a) {
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    return map_new_impl(cls, Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
}

// The arguments on a stack of the C's, let go of by rising index once the call is over or an iterator has ended, with what was
// raised then still on its way (review A36, RL-805)
Ref map_next(MapObject* lz) {
    check_native_stack(" while getting the next item of a map object");   // a chain nested deep: D-17's RecursionError (RL-1157)
    const auto& its = as_tuple(lz->iters)->items;
    std::size_t niters = its.size();
    std::vector<Obj> stack;
    stack.reserve(niters);
    auto release = [&stack] {
        for (Obj v : stack) decref(v);
        stack.clear();
    };
    std::size_t i = 0;
    bool stopped = false;
    try {
        // map_next tests strict after the step and keeps earlier arguments through check.
        try {
            for (; i < niters; ++i) {
                Ref val = iternext(its[i]);
                if (is_end(val)) break;
                stack.push_back(val.release());
            }
        } catch (const PyError& e) {
            if (!lz->strict || !is_stop_iteration(e)) rethrow(e);
            stopped = true;                     // committed to check even if clearing the error changes strict
        }
        if (i == niters) {
            Ref result = invoke(lz->func, Args{stack.data(), stack.size()});
            release();
            return result;
        }
        if (stopped || lz->strict) strict_check("map", its, i);
    } catch (...) {
        release();
        throw;
    }
    release();
    return Ref{};
}

Ref map_reduce(Obj self, Args a) {
    noargs(a, "map.__reduce__");
    auto* lz = static_cast<MapObject*>(self.object());
    const auto& its = as_tuple(lz->iters)->items;
    std::vector<Obj> items{lz->func};
    items.insert(items.end(), its.begin(), its.end());
    Ref args = tuple_copy(items);
    if (lz->strict) return tuple_new({Obj::of(type_of(self)), args.get(), boolean(true)});
    return tuple_new({Obj::of(type_of(self)), args.get()});
}

Ref map_setstate(Obj self, Args a) {
    onearg(a, "map.__setstate__");
    bool strict = truth(a.pos(0));
    static_cast<MapObject*>(self.object())->strict = strict;
    return none_ref();
}

// itertools.chain and pairwise (Modules/itertoolsmodule.c)
ClassObject* positional_type(Obj self, Args a, const char* name) {
    auto* base = static_cast<ClassObject*>(self.object());
    ClassObject* cls = new_wrapper_class(a, base);
    if (a.nkw != 0 && (cls == base || tp_init_is(cls, base)))
        raise_new("TypeError", std::string(name) + "() takes no keyword arguments");
    return cls;
}

Ref chain_from(ClassObject* cls, Ref source) {
    auto* chain = new ChainObject(cls);
    chain->source = source.release();
    return own(chain);
}

Ref chain_new(Obj self, Args a) {
    ClassObject* cls = positional_type(self, a, "chain");
    const auto n = a.npos - 1;
    const Tuple* star = star_tuple_of(a, a.data + 1, n);
    Ref args = star ? Ref::share(Obj::of(star)) : tuple_copy(std::span<const Obj>(a.data + 1, n));
    return chain_from(cls, iter(args.get()));
}

Ref chain_from_iterable(Obj cls, Args a) {
    onearg(a, "chain.from_iterable");
    return chain_from(static_cast<ClassObject*>(cls.object()), iter(a.pos(0)));
}

Ref chain_next(ChainObject* chain) {
    check_native_stack(" while getting the next item of a chain object");
    while (!chain->source.is_unset()) {
        if (chain->active.is_unset()) {
            try {
                Ref iterable = for_next(Ref::share(chain->source).get());   // PyIter_Next
                if (is_end(iterable)) {
                    decref(std::exchange(chain->source, Obj{}));
                    return Ref{};
                }
                // chain_next stores PyObject_GetIter's result (even NULL) directly. If re-entry installed
                // an active iterator, the C overwrites that pointer without releasing its count (as in RL-791).
                try {
                    chain->active = iter(iterable.get()).release();
                } catch (...) {
                    chain->active = Obj{};
                    throw;
                }
                iterable = Ref{};
                if (chain->active.is_unset()) {  // the iterable's finaliser can exhaust the chain
                    decref(std::exchange(chain->source, Obj{}));
                    return Ref{};
                }
            } catch (...) {                     // iterable goes before the source (RL-813)
                decref(std::exchange(chain->source, Obj{}));
                throw;
            }
        }
        // An error in the active iterator leaves it in place. Its StopIteration is consumed here.
        Ref item = for_next(Ref::share(chain->active).get());
        if (!is_end(item)) return item;
        decref(std::exchange(chain->active, Obj{}));
    }
    return Ref{};
}

Ref pairwise_new(Obj self, Args a) {
    ClassObject* cls = positional_type(self, a, "pairwise");
    if (a.npos != 2) raise_new("TypeError", "pairwise expected 1 argument, got " + std::to_string(a.npos - 1));
    Ref it = iter(a.pos(1));
    auto* p = new PairwiseObject(cls);
    Ref result = own(p);
    p->it = it.release();
    p->result = tuple_new({None(), None()}).release();
    return result;
}

void pairwise_clear(PairwiseObject* p) {
    decref(std::exchange(p->it, Obj{}));
    decref(std::exchange(p->old, Obj{}));
}

Ref pairwise_next(PairwiseObject* p) {
    if (p->it.is_unset()) return Ref{};
    check_native_stack(" while getting the next item of a pairwise object");
    if (p->old.is_unset()) {
        Ref first;
        try {
            first = iternext(Ref::share(p->it).get());
        } catch (...) {                         // the first pull clears old before it, even after re-entry
            decref(std::exchange(p->old, Obj{}));
            decref(std::exchange(p->it, Obj{}));
            throw;
        }
        decref(std::exchange(p->old, first.release()));
        if (p->old.is_unset() || p->it.is_unset()) {
            pairwise_clear(p);
            return Ref{};
        }
    }
    Ref old = Ref::share(p->old);                // the second pull can replace or clear both fields
    Ref next;
    try {
        next = iternext(Ref::share(p->it).get());
    } catch (...) {
        pairwise_clear(p);
        throw;
    }
    if (is_end(next)) {
        pairwise_clear(p);
        return Ref{};
    }
    p->result_tracked = true;                   // from here on the pair can hold a reference into a cycle
    Ref result = recycled_pair(p->result, old, next);
    decref(std::exchange(p->old, next.release()));
    return result;
}

// -- filter and itertools.filterfalse --
Ref filter_from(ClassObject* type, Obj func, Obj seq, Kind kind = Kind::Filter) {   // the iterator first, then the object
    Ref it = iter(seq);
    auto* lz = new FilterObject(type, kind);
    Ref made = own(lz);
    incref(func);
    lz->func = func;
    lz->it = it.release();
    return made;
}

Ref filter_vectorcall(Obj type, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "filter() takes no keyword arguments");   // _PyArg_NoKwnames
    if (a.npos != 2) raise_new("TypeError", "filter expected 2 arguments, got " + std::to_string(a.npos));   // _PyArg_CheckPositional
    return filter_from(static_cast<ClassObject*>(type.object()), a.pos(0), a.pos(1));
}

Ref filter_new(Obj self, Args a) {
    const bool inverse = self == Obj::of(types().filterfalse_);
    const char* name = inverse ? "filterfalse" : "filter";
    ClassObject* cls = positional_type(self, a, name);
    if (a.npos != 3) raise_new("TypeError", std::string(name) + " expected 2 arguments, got " + std::to_string(a.npos - 1));
    return filter_from(cls, a.pos(1), a.pos(2), inverse ? Kind::FilterFalse : Kind::Filter);
}

Ref filter_next(FilterObject* lz, bool keep_true) {
    check_native_stack(keep_true ? " while getting the next item of a filter object" : " while getting the next item of a filterfalse object");
    bool checktrue = lz->func == None() || lz->func == Obj::of(types().bool_);
    IterNext pull = iternext_slot(lz->it);       // filter_next and filterfalse_next save this across rejected items
    while (true) {
        Ref item = pull(lz->it);
        if (is_end(item)) return Ref{};
        bool ok;
        if (checktrue) {
            ok = truth(item.get());
        } else {
            Ref good = invoke(lz->func, {item.get()});   // its error lets go of the item, then goes on
            ok = truth(good.get());              // PyObject_IsTrue(good); Py_DECREF(good)
        }
        if (ok == keep_true) return item;
    }                                            // Py_DECREF(item) before the next step
}

Ref filter_reduce(Obj self, Args a) {
    noargs(a, "filter.__reduce__");
    auto* lz = static_cast<FilterObject*>(self.object());
    Ref args = tuple_new({lz->func, lz->it});
    return tuple_new({Obj::of(type_of(self)), args.get()});
}

// -- itertools.product, permutations and combinations (Modules/itertoolsmodule.c) --
Ref product_new(Obj self, Args a) {
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    std::int64_t repeat = 1;
    if (a.nkw) {
        Ref values = clinic_unpack("product", {"repeat"}, 0, 0, 1, Args{a.data + a.npos, 0, a.kwnames, a.nkw});
        repeat = ssize_arg(static_cast<List*>(values.get().object())->items[0]);
        if (repeat < 0) raise_new("ValueError", "repeat argument cannot be negative");
    }
    const std::size_t nargs = repeat == 0 ? 0 : a.npos - 1;
    if (repeat && nargs > ssize_max / sizeof(std::int64_t) / repeat) raise_new("OverflowError", "repeat argument too large");
    const std::size_t n = nargs * repeat;
    std::vector<std::int64_t> indices(n);
    Ref pools = new_tuple_of(n);
    auto& entries = as_tuple(pools.get())->items;
    for (std::size_t i = 0; i < nargs; ++i) entries[i] = sequence_tuple(a.pos(i + 1)).release();
    for (std::size_t i = nargs; i < n; ++i) {
        entries[i] = entries[i - nargs];
        incref(entries[i]);
    }
    auto* p = new ProductObject(cls);
    p->indices = std::move(indices);
    p->pool = pools.release();
    return own(p);
}

Ref permutations_new(Obj self, Args a) {
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    Ref values = clinic_unpack("permutations", {"iterable", "r"}, 0, 1, 2, Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
    const auto& args = static_cast<List*>(values.get().object())->items;
    Ref pool = sequence_tuple(args[0]);          // the iterable is consumed before r is checked
    const auto n = static_cast<std::int64_t>(as_tuple(pool.get())->items.size());
    auto r = n;
    if (args[1] != absent() && args[1] != None()) {
        if (!is_int(args[1])) raise_new("TypeError", "Expected int as r");
        r = ssize_state(args[1]);
    }
    if (r < 0) raise_new("ValueError", "r must be non-negative");
    std::vector<std::int64_t> indices(n), cycles(r);
    for (std::int64_t i = 0; i < n; ++i) indices[i] = i;
    for (std::int64_t i = 0; i < r; ++i) cycles[i] = n - i;
    auto* p = new PermutationsObject(cls);
    p->indices = std::move(indices);
    p->cycles = std::move(cycles);
    p->pool = pool.release();
    p->stopped = r > n;
    return own(p);
}

// The result belongs to the iterator until it dies. Copy it if a caller kept a reference, else recycle it in place.
Tuple* pool_result(PoolIterator* p, std::size_t n) {
    try {
        if (p->result.is_unset()) {
            p->result = new_tuple_of(n).release();
        } else if (p->result.object()->refs != 1) {
            Ref copy = tuple_copy(as_tuple(p->result)->items);
            decref(std::exchange(p->result, copy.release()));
        } else {
            as_tuple(p->result)->hash = -1;
        }
    } catch (...) {
        p->stopped = true;
        throw;
    }
    return as_tuple(p->result);
}

void replace_item(Tuple* t, std::size_t i, Obj value) {
    incref(value);
    decref(std::exchange(t->items[i], value));
}

Ref product_next(ProductObject* p) {
    if (p->stopped) return Ref{};
    const auto& pools = as_tuple(p->pool)->items;
    const bool first = p->result.is_unset();
    Tuple* result = pool_result(p, pools.size());
    if (first) {
        for (std::size_t i = 0; i < pools.size(); ++i) {
            const auto& pool = as_tuple(pools[i])->items;
            if (pool.empty()) {                  // retain the partially filled tuple as product_next does
                p->stopped = true;
                return Ref{};
            }
            replace_item(result, i, pool[0]);
        }
        return Ref::share(p->result);
    }
    for (std::size_t i = pools.size(); i-- > 0;) {
        const auto& pool = as_tuple(pools[i])->items;
        auto& index = p->indices[i];
        if (++index == static_cast<std::int64_t>(pool.size())) index = 0;
        replace_item(result, i, pool[index]);
        if (index != 0) return Ref::share(p->result);
    }
    p->stopped = true;
    return Ref{};
}

Ref permutations_next(PermutationsObject* p) {
    if (p->stopped) return Ref{};
    auto& indices = p->indices;
    const auto& pool = as_tuple(p->pool)->items;
    const std::size_t n = pool.size(), r = p->cycles.size();
    const bool first = p->result.is_unset();
    if (!first && !n) {
        p->stopped = true;
        return Ref{};
    }
    Tuple* result = pool_result(p, r);
    std::size_t start = 0;
    if (!first) {
        start = r;
        while (true) {
            if (start == 0) {
                p->stopped = true;
                return Ref{};
            }
            --start;
            auto& cycle = p->cycles[start];
            if (--cycle != 0) {
                std::swap(indices[start], indices[n - cycle]);
                break;
            }
            std::rotate(indices.begin() + start, indices.begin() + start + 1, indices.end());
            cycle = n - start;
        }
    }
    for (std::size_t i = start; i < r; ++i) replace_item(result, i, pool[indices[i]]);
    return Ref::share(p->result);
}

Ref combinations_new(Obj self, Args a) {
    ClassObject* cls = new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    Ref values = clinic_unpack("combinations", {"iterable", "r"}, 0, 2, 2, Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
    const auto& args = static_cast<List*>(values.get().object())->items;
    const auto r = ssize_arg(args[1]);           // the clinic converts r before the iterable is touched
    if (r < 0) raise_new("ValueError", "r cannot be negative");
    Ref pool = sequence_tuple(args[0]);
    std::vector<std::int64_t> indices(r);
    for (std::int64_t i = 0; i < r; ++i) indices[i] = i;
    auto* p = new CombinationsObject(cls);
    p->stopped = indices.size() > as_tuple(pool.get())->items.size();
    p->indices = std::move(indices);
    p->pool = pool.release();
    return own(p);
}

Ref combinations_next(CombinationsObject* p) {
    if (p->stopped) return Ref{};
    const auto& pool = as_tuple(p->pool)->items;
    auto& indices = p->indices;
    const std::size_t r = indices.size();
    const bool first = p->result.is_unset();
    Tuple* result = pool_result(p, r);
    std::size_t start = 0;
    if (!first) {
        start = r;
        do {
            if (start == 0) {
                p->stopped = true;
                return Ref{};
            }
            --start;
        } while (indices[start] == static_cast<std::int64_t>(start + pool.size() - r));
        ++indices[start];
        for (std::size_t i = start + 1; i < r; ++i) indices[i] = indices[i - 1] + 1;
    }
    for (std::size_t i = start; i < r; ++i) replace_item(result, i, pool[indices[i]]);
    return Ref::share(p->result);
}

Ref pool_sizeof(Obj self, Args a) {
    noargs(a, is_kind(self, Kind::Product) ? "product.__sizeof__" : is_kind(self, Kind::Combinations) ? "combinations.__sizeof__"
                                                                                                 : "permutations.__sizeof__");
    return int_from_i64(static_cast<std::int64_t>(own_size(self)));
}

template<class T> void register_pool(Kind kind) {
    destroyer(kind) = [](Object* o) {
        auto* p = static_cast<T*>(o);
        decref(std::exchange(p->pool, Obj{}));
        decref(std::exchange(p->result, Obj{}));
        detail::free_object(p);
    };
    detail::traverser(kind) = [](Object* o, std::vector<Object*>& out) {
        auto* p = static_cast<T*>(o);
        detail::visit(p->pool, out);
        detail::visit(p->result, out);
    };
}

// -- PyObject_SelfIter and the slot wrapper of tp_iternext (wrap_next: StopIteration at a clean end) --
Ref self_iter(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __iter__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    return Ref::share(self);
}
Ref next_wrapper(Obj self, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "wrapper __next__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    Ref v = own_iternext(self);
    if (!is_end(v)) return v;
    Ref exc = invoke(Obj::of(exception_class("StopIteration")), {});
    raise(exc.get());
}

void put_new(ClassObject* c, NativeFn fn) {      // tp_new_wrapper: a function bound to the type
    auto* f = new Builtin("__new__", fn, Obj::of(c), Binding::Function);
    f->owner = c;
    f->flags |= IMMORTAL;
    c->attrs.set(intern("__new__"), Obj::of(f));
}
void put_method(ClassObject* c, const char* name, NativeFn fn, Binding binding = Binding::Method) {   // a method descriptor, or the slot wrapper CPython has there
    auto* f = new Builtin(name, fn, Obj{}, binding);
    f->owner = c;
    if (cpython_attribute_kind(c, name) == "wrapper_descriptor") f->cls = types().wrapper_descriptor;
    f->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(f));
}

}  // namespace

CallableIteratorObject::CallableIteratorObject(Obj func, Obj stop) : Object(Kind::CallableIterator), callable(func), sentinel(stop) {
    cls = types().callable_iterator;
    incref(callable);
    incref(sentinel);
}

// tp_alloc of each: an object of `c`, the type or a program's class that derives from it, its fields empty
ProductObject::ProductObject(ClassObject* c) : PoolIterator(Kind::Product, types().product_, c) {}
PermutationsObject::PermutationsObject(ClassObject* c) : PoolIterator(Kind::Permutations, types().permutations_, c) {}
ReversedObject::ReversedObject(ClassObject* c) : Extensible(Kind::Reversed, types().reversed_, c) {}
EnumerateObject::EnumerateObject(ClassObject* c) : Extensible(Kind::Enumerate, types().enumerate_, c) {}
ZipObject::ZipObject(ClassObject* c) : Extensible(Kind::Zip, types().zip_, c) {}
MapObject::MapObject(ClassObject* c) : Extensible(Kind::Map, types().map_, c) {}
FilterObject::FilterObject(ClassObject* c, Kind k) : Extensible(k, k == Kind::Filter ? types().filter_ : types().filterfalse_, c) {}
ChainObject::ChainObject(ClassObject* c) : Extensible(Kind::Chain, types().chain_, c) {}
PairwiseObject::PairwiseObject(ClassObject* c) : Extensible(Kind::Pairwise, types().pairwise_, c) {}
CombinationsObject::CombinationsObject(ClassObject* c) : PoolIterator(Kind::Combinations, types().combinations_, c) {}

Ref own_iternext(Obj it) {                       // the type's tp_iternext, whatever the object's class says
    Object* o = it.object();
    switch (o->kind) {
        case Kind::CallableIterator: return calliter_next(static_cast<CallableIteratorObject*>(o));
        case Kind::Product: return product_next(static_cast<ProductObject*>(o));
        case Kind::Permutations: return permutations_next(static_cast<PermutationsObject*>(o));
        case Kind::Reversed: return reversed_next(static_cast<ReversedObject*>(o));
        case Kind::Enumerate: return enum_next(static_cast<EnumerateObject*>(o));
        case Kind::Zip: return zip_next(static_cast<ZipObject*>(o));
        case Kind::Map: return map_next(static_cast<MapObject*>(o));
        case Kind::Filter: return filter_next(static_cast<FilterObject*>(o), true);
        case Kind::FilterFalse: return filter_next(static_cast<FilterObject*>(o), false);
        case Kind::Chain: return chain_next(static_cast<ChainObject*>(o));
        case Kind::Pairwise: return pairwise_next(static_cast<PairwiseObject*>(o));
        case Kind::Combinations: return combinations_next(static_cast<CombinationsObject*>(o));
        case Kind::IOBase: return iobase_iternext(it);
        case Kind::StringIO: return stringio_iternext(it);
        case Kind::FileIO: case Kind::BufferedRWPair: return iobase_iternext(it);
        case Kind::Buffered: return buffered_kind_iternext(it);
        case Kind::TextIO: return textio_iternext(it);
        default: throw std::logic_error("own_iternext: no native iterator slot");
    }
}

void put_iterator_types(Dict* d, std::unordered_map<ClassObject*, NativeFn>& constructors) {
    Types& t = types();
    // tp_dealloc, in each one's order (the header has let go of a subclass's storage first), and tp_traverse in each one's
    destroyer(Kind::CallableIterator) = [](Object* o) {
        auto* it = static_cast<CallableIteratorObject*>(o);
        calliter_clear(it);
        detail::free_object(it);
    };
    destroyer(Kind::Reversed) = [](Object* o) {
        auto* ro = static_cast<ReversedObject*>(o);
        reversed_clear(ro);
        detail::free_object(ro);
    };
    destroyer(Kind::Enumerate) = [](Object* o) {   // enum_dealloc
        auto* en = static_cast<EnumerateObject*>(o);
        decref(std::exchange(en->it, Obj{}));
        decref(std::exchange(en->result, Obj{}));
        decref(std::exchange(en->longindex, Obj{}));
        detail::free_object(en);
    };
    destroyer(Kind::Zip) = [](Object* o) {       // zip_dealloc
        auto* lz = static_cast<ZipObject*>(o);
        decref(std::exchange(lz->iters, Obj{}));
        decref(std::exchange(lz->result, Obj{}));
        detail::free_object(lz);
    };
    destroyer(Kind::Map) = [](Object* o) {       // map_dealloc
        auto* lz = static_cast<MapObject*>(o);
        decref(std::exchange(lz->iters, Obj{}));
        decref(std::exchange(lz->func, Obj{}));
        detail::free_object(lz);
    };
    destroyer(Kind::Filter) = [](Object* o) {    // filter_dealloc
        auto* lz = static_cast<FilterObject*>(o);
        decref(std::exchange(lz->func, Obj{}));
        decref(std::exchange(lz->it, Obj{}));
        detail::free_object(lz);
    };
    detail::traverser(Kind::CallableIterator) = [](Object* o, std::vector<Object*>& out) {
        auto* it = static_cast<CallableIteratorObject*>(o);
        detail::visit(it->callable, out);
        detail::visit(it->sentinel, out);
    };
    detail::traverser(Kind::Reversed) = [](Object* o, std::vector<Object*>& out) {
        detail::visit(static_cast<ReversedObject*>(o)->seq, out);
    };
    detail::traverser(Kind::Enumerate) = [](Object* o, std::vector<Object*>& out) {
        auto* en = static_cast<EnumerateObject*>(o);
        detail::visit(en->it, out);
        detail::visit(en->result, out);
        detail::visit(en->longindex, out);
    };
    detail::traverser(Kind::Zip) = [](Object* o, std::vector<Object*>& out) {
        auto* lz = static_cast<ZipObject*>(o);
        detail::visit(lz->iters, out);
        detail::visit(lz->result, out);
    };
    detail::traverser(Kind::Map) = [](Object* o, std::vector<Object*>& out) {
        auto* lz = static_cast<MapObject*>(o);
        detail::visit(lz->iters, out);
        detail::visit(lz->func, out);
    };
    detail::traverser(Kind::Filter) = [](Object* o, std::vector<Object*>& out) {   // filter_traverse: the iterator first
        auto* lz = static_cast<FilterObject*>(o);
        detail::visit(lz->it, out);
        detail::visit(lz->func, out);
    };
    put_new(t.reversed_, reversed_new);
    put_new(t.enumerate_, enumerate_new);
    put_new(t.zip_, zip_new);
    put_new(t.map_, map_new);
    put_new(t.filter_, filter_new);
    for (ClassObject* c : {t.callable_iterator, t.reversed_, t.enumerate_, t.zip_, t.map_, t.filter_}) {
        put_method(c, "__iter__", self_iter);
        put_method(c, "__next__", next_wrapper);
    }
    put_method(t.callable_iterator, "__reduce__", calliter_reduce);
    put_method(t.reversed_, "__length_hint__", reversed_len);
    put_method(t.reversed_, "__reduce__", reversed_reduce);
    put_method(t.reversed_, "__setstate__", reversed_setstate);
    put_method(t.enumerate_, "__reduce__", enum_reduce);
    put_method(t.zip_, "__reduce__", zip_reduce);
    put_method(t.zip_, "__setstate__", zip_setstate);
    put_method(t.map_, "__reduce__", map_reduce);
    put_method(t.map_, "__setstate__", map_setstate);
    put_method(t.filter_, "__reduce__", filter_reduce);
    // the type's own call (tp_vectorcall; zip has none, and its call is zip_new's with object_init after it, which does nothing)
    constructors[t.reversed_] = reversed_vectorcall;
    constructors[t.enumerate_] = enumerate_vectorcall;
    constructors[t.zip_] = zip_call;
    constructors[t.map_] = map_vectorcall;
    constructors[t.filter_] = filter_vectorcall;
    for (auto [name, cls] : {std::pair<const char*, ClassObject*>{"reversed", t.reversed_}, {"enumerate", t.enumerate_},
                             {"zip", t.zip_}, {"map", t.map_}, {"filter", t.filter_}})
        dict_set(d, Obj::of(intern(name)), Obj::of(cls));
}

// Types made on import, in the prelude's namespace so __all__ publishes them in the module's order.
void put_itertools_types(Dict* ns) {
    Types& t = types();
    if (t.product_ == nullptr) {
        register_pool<ProductObject>(Kind::Product);
        register_pool<PermutationsObject>(Kind::Permutations);
        register_pool<CombinationsObject>(Kind::Combinations);
        destroyer(Kind::Chain) = [](Object* o) {
            auto* p = static_cast<ChainObject*>(o);
            decref(std::exchange(p->active, Obj{}));
            decref(std::exchange(p->source, Obj{}));
            detail::free_object(p);
        };
        detail::traverser(Kind::Chain) = [](Object* o, std::vector<Object*>& out) {
            auto* p = static_cast<ChainObject*>(o);
            detail::visit(p->source, out);
            detail::visit(p->active, out);
        };
        destroyer(Kind::Pairwise) = [](Object* o) {
            auto* p = static_cast<PairwiseObject*>(o);
            pairwise_clear(p);
            decref(std::exchange(p->result, Obj{}));
            detail::free_object(p);
        };
        detail::traverser(Kind::Pairwise) = [](Object* o, std::vector<Object*>& out) {
            auto* p = static_cast<PairwiseObject*>(o);
            detail::visit(p->it, out);
            detail::visit(p->old, out);
            if (p->result_tracked) detail::visit(p->result, out);
        };
        destroyer(Kind::FilterFalse) = destroyer(Kind::Filter);
        detail::traverser(Kind::FilterFalse) = detail::traverser(Kind::Filter);
        auto make = [&](const char* name, NativeFn ctor) {
            auto* c = builtin_type(name, {t.object});
            c->name_prefix = std::string_view("itertools.").size();
            c->qualname = c->name.substr(c->name_prefix);
            put_new(c, ctor);
            present_methods(c);                 // tp_getattro = PyObject_GenericGetAttr
            put_method(c, "__iter__", self_iter);
            put_method(c, "__next__", next_wrapper);
            if (ctor == chain_new) put_method(c, "from_iterable", chain_from_iterable, Binding::ClassMethod);
            if (cpython_has(name, "__sizeof__")) put_method(c, "__sizeof__", pool_sizeof);
            present_builtin_class(c);
            if (ctor == chain_new) {            // chain_methods includes __class_getitem__ before type_ready sets __doc__
                const Str* doc = BELLA_NAME("__doc__");
                c->attrs.set(doc, c->attrs.pop(doc));
            }
            c->attrs.set(BELLA_NAME("__module__"), Obj::of(intern("itertools")));
            c->bump();
            return c;
        };
        t.chain_ = make("itertools.chain", chain_new);
        t.combinations_ = make("itertools.combinations", combinations_new);
        t.filterfalse_ = make("itertools.filterfalse", filter_new);
        t.pairwise_ = make("itertools.pairwise", pairwise_new);
        t.permutations_ = make("itertools.permutations", permutations_new);
        t.product_ = make("itertools.product", product_new);
    }
    for (ClassObject* c : {t.chain_, t.combinations_, t.filterfalse_, t.pairwise_, t.permutations_, t.product_})
        dict_set(ns, Obj::of(intern(c->qualname)), Obj::of(c));
}

void put_iterating_builtins(Dict* d) {          // make_builtins' put_builtin, for these
    for (auto [name, fn] : {std::pair<const char*, NativeFn>{"min", b_min}, {"max", b_max}, {"sum", b_sum}, {"any", b_any}, {"all", b_all}}) {
        Ref b = own(new Builtin(name, fn));
        dict_set(d, Obj::of(intern(name)), b.get());
    }
}

}  // namespace bella
