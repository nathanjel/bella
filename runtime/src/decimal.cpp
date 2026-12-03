// _decimal's primitives (runtime/prelude/_decimal.py): _mpd(op, ...), libmpdec 4.0.0's calls on packed numbers and packed
// contexts (decimal_core.hpp, which the tests' CPython extension tools/decimal/harness_ext.cpp runs too), with the runtime's
// objects in and out; and _context_var_type, Python/context.c's ContextVar, which the C module has without an import.
#include "bella/runtime.hpp"

#include <cstdint>
#include <string>
#include <vector>

#include "decimal_core.hpp"

namespace bella {
namespace {

deccore::Value to_value(Obj o) {
    if (o == None()) return deccore::Value::none();
    if (is_kind(o, Kind::Bytes)) return deccore::Value::bytes(bytes_data(o));
    if (const Str* s = as_str(o); s != nullptr) return deccore::Value::text(s->text);
    if (is_int(o)) {
        deccore::Int v;
        int_words(o, v.neg, v.words);
        return deccore::Value::of(std::move(v));
    }
    raise_new("SystemError", "_decimal primitive: no value for a '" + type_of(o)->name + "' object");
}

Ref from_value(const deccore::Value& v) {
    switch (v.kind) {
    case deccore::Value::Kind::None: return none_ref();
    case deccore::Value::Kind::Bytes: return bytes_new(v.data);
    case deccore::Value::Kind::Text: return str_new(v.data);
    case deccore::Value::Kind::Int: return int_from_words(v.integer.neg, v.integer.words);
    }
    return none_ref();
}

}  // namespace

Ref i_mpd(Obj, Args a) {                           // _mpd(op, ...): one result as it is, several as a tuple
    if (a.nkw != 0 || a.npos < 1) raise_new("SystemError", "_decimal primitive: _mpd(op, ...)");
    const auto op = static_cast<int>(index_value(a.pos(0)));
    deccore::Values in;
    in.reserve(a.npos - 1);
    for (std::size_t i = 1; i < a.npos; ++i) in.push_back(to_value(a.pos(i)));
    deccore::Values out;
    try {
        out = deccore::run(op, in);
    } catch (const deccore::NoMemory&) {           // MPD_Malloc_error where the C module says PyErr_NoMemory
        raise_no_memory();
    } catch (const deccore::Misuse& e) {
        raise_new("SystemError", e.what());
    } catch (const std::bad_alloc&) {
        raise_no_memory();
    }
    if (out.size() == 1) return from_value(out[0]);
    std::vector<Ref> held;
    held.reserve(out.size());
    for (const deccore::Value& v : out) held.push_back(from_value(v));
    std::vector<Obj> items;
    items.reserve(held.size());
    for (const Ref& r : held) items.push_back(r.get());
    return tuple_copy(items);
}

Ref i_context_var_type(Obj, Args a) {             // contextvars.ContextVar, from _contextvars made for the runtime's use (D-30)
    positional_only(a, "_context_var_type", 0, 0);
    Module* m = native_module_create("_contextvars");
    Obj type = dict_get(m->dict, Obj::of(BELLA_NAME("ContextVar")));
    if (!is_kind(type, Kind::Class)) throw NotImplemented("_decimal's context variable without _contextvars' ContextVar");
    return Ref::share(type);
}

}  // namespace bella
