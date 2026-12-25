// Modules/_interpretersmodule.c on the single-threaded runtime. concurrent.futures
// probes the module for its export list. Keep the clinic's checks before the first
// operation that would need interpreter state (in particular, before looking up an ID).
#include "bella/runtime.hpp"

namespace bella {
namespace {

[[noreturn]] void stop(const char* operation) {
    throw NotImplemented(std::string("_interpreters.") + operation + " (subinterpreters)");
}

std::string shown(Obj value) {
    return as_str(repr_of(value).get())->text;
}

// Python/pystate.c, _PyInterpreterState_ObjectToID
void check_id(Obj id) {
    if (!is_int(id) && type_lookup(type_of(id), BELLA_NAME("__index__")).is_unset())
        raise_new("TypeError", "interpreter ID must be an int, got " + name_cut(type_of(id)->name, 100));
    Ref index = int_index_of(id);
    std::int64_t n;
    if (!int_fits_i64(index.get(), n)) raise_new("OverflowError", "int too big to convert");
    if (n < 0) raise_new("ValueError", "interpreter ID must be a non-negative int, got " + shown(id));
}

void check_config_name(Obj value, bool parse_tuple) {
    std::string name = utf8_with_errors(value, "strict");
    if (auto nul = name.find('\0'); nul != std::string::npos) {
        if (parse_tuple) raise_new("ValueError", "embedded null character");
        name.resize(nul);                         // create uses PyUnicode_AsUTF8 and strcmp
    }
    if (!name.empty() && name != "default" && name != "isolated" && name != "legacy" && name != "empty")
        raise_new("ValueError", "unsupported config name '" + name + "'");
}

// Python/interpconfig.c, interp_config_from_dict. Consume a private copy in field order.
void check_config_dict(Dict* d, bool overrides) {
    for (const char* field : {"use_main_obmalloc", "allow_fork", "allow_exec", "allow_threads", "allow_daemon_threads",
                              "check_multi_interp_extensions", "gil"}) {
        Obj key = Obj::of(intern(field));
        Obj item = dict_get(d, key);
        if (item.is_unset()) {
            if (overrides) continue;
            raise_new("ValueError", std::string("missing config key: ") + field);
        }
        if (std::string_view(field) == "gil") {
            if (!as_str(item)) raise_new("TypeError", "invalid config type: gil");
            std::string gil = utf8_with_errors(item, "strict").substr(0, 19);
            if (auto nul = gil.find('\0'); nul != std::string::npos) gil.resize(nul);
            if (gil != "default" && gil != "shared" && gil != "own") {
                const std::string replace = "replace";   // %s if the 19-byte buffer cut a character
                Ref text = unicode_decode(gil, nullptr, &replace);
                raise_new("ValueError", "unsupported interpreter config .gil value '" + as_str(text.get())->text + "'");
            }
        } else if (item != boolean(true) && item != boolean(false)) {
            raise_new("TypeError", std::string("invalid config type: ") + field);
        }
        dict_del(d, key);
    }
    if (d->used != 0)
        raise_new("ValueError", "config dict has " + std::to_string(d->used) +
                  (d->used == 1 ? " extra item (" : " extra items (") + shown(Obj::of(d)) + ")");
}

Ref new_config(Obj, Args a) {
    if (a.npos > 1)
        raise_new("TypeError", "_interpreters.new_config() takes at most 1 argument (" + std::to_string(a.npos) + " given)");
    if (a.npos) {
        if (!as_str(a.pos(0)))
            raise_new("TypeError", parsed_argument_message("_interpreters.new_config() argument 1 must be str, not ", a.pos(0)));
        check_config_name(a.pos(0), true);
    }
    if (a.nkw) {
        Ref overrides = dict_new();
        auto* d = static_cast<Dict*>(overrides.get().object());
        for (std::size_t i = 0; i < a.nkw; ++i) dict_set(d, Obj::of(a.kwnames[i]), a.kw(i));
        check_config_dict(d, true);
    }
    stop("new_config");
}

void check_config(Obj config) {
    if (config == absent() || config == None()) return;
    if (as_str(config)) return check_config_name(config, false);
    Ref fields;
    try {
        fields = getattr(config, BELLA_NAME("__dict__"));
    } catch (const PyError&) {
        raise_new("TypeError", "bad config " + shown(config));
    }
    if (!is_dict(fields.get())) raise_new("TypeError", "dict expected");
    Ref copy = dict_copy(static_cast<Dict*>(fields.get().object()));
    check_config_dict(static_cast<Dict*>(copy.get().object()), false);
}

[[noreturn]] void no_args(const char* name, Args a) {
    std::string call = std::string("_interpreters.") + name + "()";
    if (a.nkw) raise_new("TypeError", call + " takes no keyword arguments");
    if (a.npos) raise_new("TypeError", call + " takes no arguments (" + std::to_string(a.npos) + " given)");
    stop(name);
}

// The clinic converts in declaration order. In this module every keyword-only
// parameter is a bool. Its truth test can run Python before the ID lookup.
Ref operation(const char* name, Args a, std::initializer_list<const char*> names, int required, int positional) {
    if (names.size() == 0) no_args(name, a);
    Ref bound = clinic_unpack(name, names, 0, required, positional, a);
    const auto& args = static_cast<List*>(bound.get().object())->items;
    for (std::size_t i = 0; i < names.size(); ++i) {
        Obj value = args[i];
        if (value == absent()) continue;
        std::string_view param = names.begin()[i];
        const char* expected = nullptr;
        if (i >= static_cast<std::size_t>(positional)) truth(value);
        else if ((param == "shared" || param == "updates" || param == "kwargs") && !is_dict(value)) expected = "dict";
        else if (param == "args" && !is_kind(value, Kind::Tuple)) expected = "tuple";
        else if (param == "script" && !as_str(value)) expected = "str";
        if (expected)
            raise_new("TypeError", std::string(name) + "() argument '" + std::string(param) + "' must be " + expected +
                      ", not " + bad_argument_type(value));
    }
    std::string_view first = *names.begin();
    if (first == "id") {
        if (args[0] != None() || std::string_view(name) != "get_config") check_id(args[0]);
    } else if (first == "config") {
        check_config(args[0]);
    } else if (first == "exc" && args[0] != absent() && args[0] != None() && !is_exception_instance(args[0])) {
        raise_new("TypeError", "expected exception, got " + shown(args[0]));
    }
    stop(name);
}

ClassObject* interpreter_error(const char* name, ClassObject* base) {
    const std::string prefix = "concurrent.interpreters.";
    ClassObject* c = make_class({.name = prefix + name, .bases = {base}, .static_type = true});
    c->name_prefix = prefix.size();
    c->qualname = name;
    c->has_weakref = false;
    present_builtin_class(c);
    return c;
}

ClassObject* buffer_view() {
    ClassObject* c = builtin_type("_interpreters.CrossInterpreterBufferView", {types().object});
    c->name_prefix = std::string_view("_interpreters.").size();
    c->qualname = "CrossInterpreterBufferView";
    c->disallow_instantiation = true;
    auto* f = new Builtin("__buffer__", [](Obj, Args) -> Ref { stop("CrossInterpreterBufferView.__buffer__"); },
                          Obj{}, Binding::Method);
    f->owner = c;
    f->cls = types().wrapper_descriptor;
    f->flags |= IMMORTAL;
    c->attrs.set(BELLA_NAME("__buffer__"), Obj::of(f));
    c->attrs.set(BELLA_NAME("__doc__"), None());
    c->attrs.set(BELLA_NAME("__module__"), Obj::of(BELLA_NAME("_interpreters")));
    return c;
}

}  // namespace

void fill_interpreters(Module* m) {
    auto put = [m](const char* name, Obj value) { dict_set(m->dict, Obj::of(intern(name)), value); };
    put("__doc__", cpython_doc("_interpreters"));
    put("new_config", own(new Builtin("new_config", new_config)).get());
#define OP(NAME, MIN, MAX, ...) \
    put(#NAME, own(new Builtin(#NAME, [](Obj, Args a) { return operation(#NAME, a, {__VA_ARGS__}, MIN, MAX); })).get())
    OP(create, 0, 1, "config", "reqrefs");
    OP(destroy, 1, 1, "id", "restrict");
    OP(list_all, 0, 0, "require_ready");
    OP(get_current, 0, 0);
    OP(get_main, 0, 0);
    OP(is_running, 1, 1, "id", "restrict");
    OP(get_config, 1, 1, "id", "restrict");
    OP(whence, 1, 1, "id");
    OP(exec, 2, 3, "id", "code", "shared", "restrict");
    OP(call, 2, 4, "id", "callable", "args", "kwargs", "preserve_exc", "restrict");
    OP(run_string, 2, 3, "id", "script", "shared", "restrict");
    OP(run_func, 2, 3, "id", "func", "shared", "restrict");
    OP(set___main___attrs, 2, 2, "id", "updates", "restrict");
    OP(incref, 1, 1, "id", "implieslink", "restrict");
    OP(decref, 1, 1, "id", "restrict");
    OP(is_shareable, 1, 1, "obj");
    OP(capture_exception, 0, 1, "exc");
#undef OP
    int whence = 0;
    for (const char* key : {"WHENCE_UNKNOWN", "WHENCE_RUNTIME", "WHENCE_LEGACY_CAPI", "WHENCE_CAPI", "WHENCE_XI", "WHENCE_STDLIB"})
        put(key, Obj::small(whence++));
    ClassObject* error = interpreter_error("InterpreterError", exception_class("Exception"));
    put("InterpreterError", Obj::of(error));
    put("InterpreterNotFoundError", Obj::of(interpreter_error("InterpreterNotFoundError", error)));
    // PyErr_NewException creates a heap type with the bare tp_name.
    Ref bases = tuple_new({Obj::of(exception_class("TypeError"))});
    Ref ns = dict_new();
    dict_set(static_cast<Dict*>(ns.get().object()), Obj::of(BELLA_NAME("__module__")), Obj::of(BELLA_NAME("concurrent.interpreters")));
    Ref share = invoke(Obj::of(types().type), {Obj::of(BELLA_NAME("NotShareableError")), bases.get(), ns.get()});
    put("NotShareableError", share.get());
    put("CrossInterpreterBufferView", Obj::of(buffer_view()));
}

}  // namespace bella
