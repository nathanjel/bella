// The containers' repr in C++ (the final round's A1; the author's option C of 2026-12-01), each in the shape of CPython 3.15.2's C:
// list_repr and list_repr_impl (Objects/listobject.c), tuple_repr (tupleobject.c), anydict_repr_impl, frozendict_repr and
// dictview_repr (dictobject.c), set_repr_lock_held (setobject.c), with Py_ReprEnter and Py_ReprLeave (object.c) and
// PyUnicodeWriter_WriteRepr (unicode_writer.c). They were the builtins prelude's compiled Python, which took about two
// kilobytes of the native stack a level and scanned the guard's list in Python: a list nested 50 000 deep took 73 s.
//
// What the C does, and so what is done here: the guard is entered before an empty dict or set is told apart; a list's length
// is read again at each item, which is held while its repr is made; a dict is walked by position as it is at each step, its key
// and value held; a set's items are taken into a list first and shown by that list's repr; a view shows "%s(%R)" of
// PySequence_List; the type's name is read where the C formats it. On an error the guard is left first, then what was held goes.
#include "bella/runtime.hpp"

#include <charconv>
#include <cstdint>
#include <string>

namespace bella {
namespace {
List* running = nullptr;                         // Py_ReprEnter's list (the thread state's "Py_Repr"): made at the first entry

// PyUnicodeWriter_WriteRepr: an exact int is written as _PyLong_FormatWriter writes it, without PyObject_Repr (no signal check
// of its own, no stack check); anything else is PyObject_Repr's text, the characters of whatever str came back. A small int's
// digits and an exact str's repr are written into the text with no object made for them, each out of line, so that the frame
// a nesting repeats keeps none of their room.
[[gnu::noinline]] void write_small_int(std::string& out, std::int64_t v) {
    if (v != 0) check_signals_if_tripped();      // long_to_decimal_string_internal: SIGCHECK once a digit, so not for 0
    char buf[24];
    auto [end, ec] = std::to_chars(buf, buf + sizeof buf, v);
    out.append(buf, end);
}
[[gnu::noinline]] void write_exact_str(std::string& out, const Str* s) {
    check_signals_if_tripped();                  // PyObject_Repr's two checks, then unicode_repr
    check_native_stack(" while getting the repr of an object");
    out += str_repr_of(s);
}
inline void write_repr(std::string& out, Obj item) {
    if (item.is_small()) return write_small_int(out, item.small_value());
    if (is_exact_str(item)) return write_exact_str(out, as_str(item));
    Ref r = is_kind(item, Kind::BigInt) ? repr_unchecked(item) : repr_of(item);
    out += as_str(r.get())->text;
}

void repr_args(Args a) {                         // wrapper_call, check_num_args: __repr__ takes nothing
    if (a.nkw != 0) raise_new("TypeError", "wrapper __repr__() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
}

Ref list_repr(Obj self) {                        // list_repr, list_repr_impl
    auto* l = static_cast<List*>(self.object());
    if (l->items.empty()) return str_new("[]");
    if (repr_enter(self) != 0) return str_new("[...]");
    std::string out = "[";
    Ref item;
    try {
        for (std::size_t i = 0; i < l->items.size(); ++i) {   // the size again at each item: a repr may change the list
            item = Ref::share(l->items[i]);                     // held: a repr may take it out of the list
            if (i > 0) out += ", ";
            write_repr(out, item.get());
            item = Ref{};
        }
    } catch (...) {
        repr_leave(self);
        item = Ref{};
        throw;
    }
    out += ']';
    repr_leave(self);
    return str_take(std::move(out));
}

Ref tuple_repr(Obj self) {                       // tuple_repr
    auto* t = static_cast<Tuple*>(self.object());
    std::size_t n = t->items.size();
    if (n == 0) return str_new("()");
    if (repr_enter(self) != 0) return str_new("(...)");
    std::string out = "(";
    try {
        for (std::size_t i = 0; i < n; ++i) {
            if (i > 0) out += ", ";
            write_repr(out, t->items[i]);
        }
    } catch (...) {
        repr_leave(self);
        throw;
    }
    if (n == 1) out += ',';
    out += ')';
    repr_leave(self);
    return str_take(std::move(out));
}

Ref anydict_repr(Obj self) {                     // anydict_repr_impl: a dict's, a frozendict's within its name
    if (repr_enter(self) != 0) return str_new("{...}");
    auto* d = static_cast<Dict*>(self.object());
    if (d->used == 0) {
        repr_leave(self);
        return str_new("{}");
    }
    std::string out = "{";
    Ref key, value;
    try {
        bool first = true;
        // _PyDict_Next, the dict as it is now: a combined table by its slots, a deleted one skipped; a split table (an instance's
        // dict) by the position in its order, which a deletion compacts (get_index_from_order; RL-1125)
        for (std::size_t pos = 0;;) {
            std::size_t i = 0;
            if (d->split) {
                if (pos >= d->used) break;
                for (std::size_t live = 0; i < d->entries.size(); ++i)
                    if (!d->entries[i].key.is_unset() && live++ == pos) break;
                ++pos;
            } else {
                while (pos < d->entries.size() && d->entries[pos].key.is_unset()) ++pos;
                if (pos >= d->entries.size()) break;
                i = pos++;
            }
            key = Ref::share(d->entries[i].key);                // held: a repr may delete the entry
            value = Ref::share(d->entries[i].value);
            if (!first) out += ", ";
            first = false;
            write_repr(out, key.get());
            out += ": ";
            write_repr(out, value.get());
            key = Ref{};
            value = Ref{};
        }
    } catch (...) {
        repr_leave(self);
        key = Ref{};
        value = Ref{};
        throw;
    }
    out += '}';
    repr_leave(self);
    return str_take(std::move(out));
}

Ref frozendict_repr(Obj self) {                  // frozendict_repr: "%s()" when empty, else "%s(%U)" around the dict's text
    if (static_cast<Dict*>(self.object())->used == 0) return str_new(type_of(self)->name + "()");
    Ref inner = anydict_repr(self);
    return str_take(type_of(self)->name + "(" + as_str(inner.get())->text + ")");
}

Ref set_repr(Obj self) {                         // set_repr_lock_held: set's and frozenset's
    if (repr_enter(self) != 0) return str_new(type_of(self)->name + "(...)");
    auto* so = static_cast<SetObject*>(self.object());
    if (so->used == 0) {
        repr_leave(self);
        return str_new(type_of(self)->name + "()");
    }
    Ref listrepr;
    {
        Ref keys = list_new({});                 // the items as they are now (gh-129967), shown by the list's repr
        static_cast<List*>(keys.get().object())->items.reserve(so->used);
        for (const auto& e : so->table)
            if (!e.key.is_unset()) list_append(keys.get(), e.key);
        try {
            listrepr = repr_of(keys.get());
        } catch (...) {
            keys = Ref{};                        // Py_DECREF(keys), then Py_ReprLeave
            repr_leave(self);
            throw;
        }
    }
    const std::string& text = as_str(listrepr.get())->text;   // repr(keys)[1:-1]: "[" and "]" are one byte each
    std::string inner = "{" + text.substr(1, text.size() - 2) + "}";
    listrepr = Ref{};
    Ref result = type_of(self) == types().set ? str_take(std::move(inner)) : str_take(type_of(self)->name + "(" + inner + ")");
    repr_leave(self);
    return result;
}

Ref dictview_repr(Obj self) {                    // dictview_repr: "%s(%R)" of PySequence_List
    if (repr_enter(self) != 0) return str_new("...");
    Ref result;
    try {
        Ref seq = invoke(Obj::of(types().list), {self});
        std::string out = type_of(self)->name + "(";  // %s first, then %R
        Ref r = repr_of(seq.get());
        out += as_str(r.get())->text;
        out += ')';
        result = str_take(std::move(out));
    } catch (...) {
        repr_leave(self);
        throw;
    }
    repr_leave(self);
    return result;
}

Ref list_repr_slot(Obj self, Args a) { repr_args(a); return list_repr(self); }
Ref tuple_repr_slot(Obj self, Args a) { repr_args(a); return tuple_repr(self); }
Ref dict_repr_slot(Obj self, Args a) { repr_args(a); return anydict_repr(self); }
Ref frozendict_repr_slot(Obj self, Args a) { repr_args(a); return frozendict_repr(self); }
Ref set_repr_slot(Obj self, Args a) { repr_args(a); return set_repr(self); }
Ref dictview_repr_slot(Obj self, Args a) { repr_args(a); return dictview_repr(self); }

// the slot wrappers this file puts on the types, so that a subclass that does not override __repr__ is known by its lookup
Obj list_slot, tuple_slot, dict_slot, frozendict_slot, set_slot, frozenset_slot, keys_slot, values_slot, items_slot;

Obj repr_slot(ClassObject* c, NativeFn fn) {     // as slots.cpp's slot(): one the class has already is kept
    if (const Obj* held = c->attrs.find(BELLA_NAME("__repr__"))) return *held;
    auto* f = new Builtin("__repr__", fn, Obj{}, Binding::Method);
    f->owner = c;
    f->flags |= IMMORTAL;
    c->attrs.set(BELLA_NAME("__repr__"), Obj::of(f));
    return Obj::of(f);
}
}  // namespace

// Py_ReprEnter: 1 when the object is in the list already (by identity, from the end), else 0 with the object appended, held
int repr_enter(Obj v) {
    if (running == nullptr) {
        Ref l = list_new({});
        running = static_cast<List*>(l.release().object());
    }
    for (std::size_t i = running->items.size(); i-- > 0;)
        if (running->items[i] == v) return 1;
    list_append(Obj::of(running), v);
    return 0;
}
// Py_ReprLeave: the last entry that is the object goes (PyList_SetSlice, which lets go of it); nothing else changes
void repr_leave(Obj v) {
    if (running == nullptr) return;
    auto& items = running->items;
    for (std::size_t i = items.size(); i-- > 0;)
        if (items[i] == v) {
            items.erase(items.begin() + static_cast<std::ptrdiff_t>(i));
            decref(v);
            return;
        }
}

// The container's own tp_repr, when what its type's __repr__ is the slot wrapper this file installed (the type itself, or a
// subclass that does not override it, as CPython's inherited tp_repr); else null, and the caller asks __repr__
ReprFn container_repr_of(Obj v) {
    if (!v.is_object()) return nullptr;
    ClassObject* c = type_of(v);
    Types& t = types();
    ReprFn f = nullptr;
    Obj slot;
    switch (v.object()->kind) {
        case Kind::List:
            if (c == t.list) return list_repr;
            f = list_repr, slot = list_slot;
            break;
        case Kind::Tuple:
            if (c == t.tuple) return tuple_repr;
            f = tuple_repr, slot = tuple_slot;
            break;
        case Kind::Dict:
            if (is_frozendict(v)) {
                if (c == t.frozendict) return frozendict_repr;
                f = frozendict_repr, slot = frozendict_slot;
            } else {
                if (c == t.dict) return anydict_repr;
                f = anydict_repr, slot = dict_slot;
            }
            break;
        case Kind::Set:
            if (c == t.set || c == t.frozenset) return set_repr;
            f = set_repr, slot = static_cast<SetObject*>(v.object())->frozen ? frozenset_slot : set_slot;
            break;
        case Kind::DictView: {
            if (c == t.dict_keys || c == t.dict_values || c == t.dict_items) return dictview_repr;
            Obj found = type_lookup(c, BELLA_NAME("__repr__"));
            return found == keys_slot || found == values_slot || found == items_slot ? dictview_repr : nullptr;
        }
        default: return nullptr;
    }
    return type_lookup(c, BELLA_NAME("__repr__")) == slot ? f : nullptr;
}

void init_container_reprs() {                    // from init_slots, after the preludes' __type_methods__
    Types& t = types();
    list_slot = repr_slot(t.list, list_repr_slot);
    tuple_slot = repr_slot(t.tuple, tuple_repr_slot);
    dict_slot = repr_slot(t.dict, dict_repr_slot);
    frozendict_slot = repr_slot(t.frozendict, frozendict_repr_slot);
    set_slot = repr_slot(t.set, set_repr_slot);
    frozenset_slot = repr_slot(t.frozenset, set_repr_slot);
    keys_slot = repr_slot(t.dict_keys, dictview_repr_slot);
    values_slot = repr_slot(t.dict_values, dictview_repr_slot);
    items_slot = repr_slot(t.dict_items, dictview_repr_slot);
}
}  // namespace bella
