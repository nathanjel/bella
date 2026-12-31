// runtime/src/imports.cpp -- the import system's C half (bella/runtime.hpp; docs/emitter.md
// section 7): IMPORT_NAME, IMPORT_FROM and import * as Python/ceval.c and Python/intrinsics.c run
// them, builtins.__import__ as Python/import.c's PyImport_ImportModuleLevelObject, and the module
// type's attribute access, repr and dir as Objects/moduleobject.c (CPython 3.15.2). Where
// import.c calls into importlib._bootstrap, this calls the prelude's copy of it
// (runtime/prelude/bootstrap.py): _find_and_load and _handle_fromlist. The finder is the closed
// world's registry of compiled modules (spec section 8), which the program's main unit hands over.
#include <pthread.h>
#include <time.h>
#include <unistd.h>

#include <cerrno>

#include "bella/runtime.hpp"

#include <algorithm>
#include <climits>
#include <filesystem>
#include <unordered_set>
#include <cstdint>
#include <unordered_map>

namespace bella {
void fill_posixsubprocess(Module*);               // runtime/src/posixsubprocess.cpp
void fill_asyncio(Module*);                       // runtime/src/asyncio.cpp
void exec_asyncio(Module*);
void fill_queue(Module*);                         // runtime/src/queue.cpp
void fill_interpreters(Module*);                  // runtime/src/interpreters.cpp
namespace prelude_itertools { Ref module_body(Module* m); }   // runtime/prelude/itertools.py
namespace prelude_operator { Ref module_body(Module* m); }    // runtime/prelude/_operator.py
namespace prelude_thread { Ref module_body(Module* m); }      // runtime/prelude/_thread.py
void put_deque_methods(Dict* ns);   // deque.cpp
namespace prelude_collections { Ref module_body(Module* m); } // runtime/prelude/_collections.py
namespace prelude_string { Ref module_body(Module* m); }      // runtime/prelude/_string.py
namespace prelude_stat { Ref module_body(Module* m); }        // runtime/prelude/_stat.py
namespace prelude_functools { Ref module_body(Module* m); }   // runtime/prelude/_functools.py
namespace prelude_errno { Ref module_body(Module* m); }       // runtime/prelude/errno.py
namespace prelude_posix { Ref module_body(Module* m); }       // runtime/prelude/posix.py
namespace prelude_sre { Ref module_body(Module* m); }         // runtime/prelude/_sre.py
namespace prelude_codecs { Ref module_body(Module* m); }      // runtime/prelude/_codecs.py
namespace prelude_io { Ref module_body(Module* m); }          // runtime/prelude/_io.py
namespace prelude_pwd { Ref module_body(Module* m); }         // runtime/prelude/pwd.py
namespace prelude_grp { Ref module_body(Module* m); }         // runtime/prelude/grp.py
namespace prelude_locale { Ref module_body(Module* m); }      // runtime/prelude/_locale.py
namespace prelude_zlib { Ref module_body(Module* m); }        // runtime/prelude/zlib.py
namespace prelude_ast { Ref module_body(Module* m); }         // runtime/prelude/_ast.py
namespace prelude_typing { Ref module_body(Module* m); }      // runtime/prelude/_typing.py
namespace prelude_json { Ref module_body(Module* m); }        // runtime/prelude/_json.py
namespace prelude_decimal { Ref module_body(Module* m); }     // runtime/prelude/_decimal.py
namespace prelude_binascii { Ref module_body(Module* m); }    // runtime/prelude/binascii.py
namespace prelude_struct { Ref module_body(Module* m); }      // runtime/prelude/_struct.py
namespace prelude_time { Ref module_body(Module* m); }        // runtime/prelude/time.py
namespace prelude_math_integer { Ref module_body(Module* m); }   // runtime/prelude/_math_integer.py
namespace prelude_cmath { Ref module_body(Module* m); }       // runtime/prelude/cmath.py
namespace prelude_unicodedata { Ref module_body(Module* m); }   // runtime/prelude/unicodedata.py
namespace prelude_math { Ref module_body(Module* m); }        // runtime/prelude/math.py
namespace prelude_md5 { Ref module_body(Module* m); }         // runtime/prelude/_md5.py
namespace prelude_sha1 { Ref module_body(Module* m); }        // runtime/prelude/_sha1.py
namespace prelude_sha2 { Ref module_body(Module* m); }        // runtime/prelude/_sha2.py
namespace prelude_sha3 { Ref module_body(Module* m); }        // runtime/prelude/_sha3.py
namespace prelude_blake2 { Ref module_body(Module* m); }      // runtime/prelude/_blake2.py
namespace prelude_hmac { Ref module_body(Module* m); }        // runtime/prelude/_hmac.py
namespace prelude_csv { Ref module_body(Module* m); }         // runtime/prelude/_csv.py
void put_context_methods(Module* ns);   // context.cpp
namespace prelude_contextvars { Ref module_body(Module* m); }   // runtime/prelude/_contextvars.py
namespace prelude_bisect { Ref module_body(Module* m); }      // runtime/prelude/_bisect.py
namespace prelude_random { Ref module_body(Module* m); }      // runtime/prelude/_random.py
namespace prelude_statistics { Ref module_body(Module* m); }  // runtime/prelude/_statistics.py
namespace prelude_heapq { Ref module_body(Module* m); }       // runtime/prelude/_heapq.py
namespace prelude_opcode { Ref module_body(Module* m); }      // runtime/prelude/_opcode.py
namespace prelude_warnings { Ref module_body(Module* m); }    // runtime/prelude/_warnings.py
namespace prelude_tokenize { Ref module_body(Module* m); }    // runtime/prelude/_tokenize.py
namespace prelude_suggestions { Ref module_body(Module* m); }   // runtime/prelude/_suggestions.py
namespace prelude_imp { Ref module_body(Module* m); }         // runtime/prelude/_imp.py
namespace prelude_atexit { Ref module_body(Module* m); }      // runtime/prelude/atexit.py
namespace prelude_gc { Ref module_body(Module* m); }          // runtime/prelude/gc.py
namespace prelude_annotate_rt { Ref module_body(Module* m); }   // pipeline/staging/annotate_rt.py: the S-1 entry points' loads
namespace prelude_signal { Ref module_body(Module* m); }      // runtime/prelude/_signal.py
namespace prelude_weakref { Ref module_body(Module* m); }     // runtime/prelude/_weakref.py

// defined below, with the lazy imports
void clear_lazy_submodule(const std::string& name, bool bind);
void register_lazy_on_parent(const std::string& name, Obj source);
Ref try_load_lazy_submodule(Module* m, const Str* attr_name, bool suppress, bool& recheck_dict);
Ref lazy_import_from(Obj v, const Str* name);

namespace {
const Str* N(const char* s) { return intern(s); }

struct Compiled {
    ModuleBody body;
    std::string origin;
    bool package;
    ModuleKind kind;
};
std::unordered_map<std::string, Compiled>& registry() {
    static std::unordered_map<std::string, Compiled> table;
    return table;
}
std::string& sys_path_0() {                      // the program's directory (config->sys_path_0)
    static std::string dir;
    return dir;
}
Dict*& interp_modules() {                        // interp->modules: the dict sys.modules started as
    static Dict* d = nullptr;
    return d;
}
Obj& import_func() {                             // interp->import_func: builtins.__import__ at start-up
    static Obj f;
    return f;
}
Module*& sys_module() {
    static Module* m = nullptr;
    return m;
}
bool& has_lazy_submodules();
Ref lazy_import_module_level(Obj name, Obj builtins, Obj globals, Obj fromlist, std::int64_t level);
Obj& lazy_import_func() {                        // interp->lazy_import_func
    static Obj f;
    return f;
}
bool has_descr_get(Obj found) {                  // Py_TYPE(descr)->tp_descr_get != NULL
    return !type_lookup(type_of(found), BELLA_NAME("__get__")).is_unset();
}

Ref optional_attr(Obj o, const Str* name) { return optional_getattr(o, name); }

Ref import_error(const char* type, const std::string& message, Obj name, Obj path, Obj name_from) {
    Ref msg = str_new(message);
    return invoke_kw(Obj::of(exception_class(type)), {msg.get()}, {BELLA_NAME("name"), BELLA_NAME("path"), BELLA_NAME("name_from")},
                     {name.is_unset() ? None() : name, path.is_unset() ? None() : path,
                      name_from.is_unset() ? None() : name_from});
}

// import_get_module: sys.modules[name] as the interpreter holds it, Unset if absent
Ref get_module(Obj name) {
    Dict* modules = interp_modules();
    if (modules == nullptr) raise_new("RuntimeError", "unable to get sys.modules");
    Obj v = dict_get(modules, name);
    return v.is_unset() ? Ref{} : Ref::share(v);
}

// _PyModuleSpec_IsInitializing: spec._initializing, true by its truth
bool spec_is_initializing(Obj spec) {
    if (spec.is_unset()) return false;
    Ref v = optional_attr(spec, BELLA_NAME("_initializing"));
    return !v.get().is_unset() && truth(v.get());
}

bool importlib_ready = false;                    // the start is over: the import system's functions are its module's attributes
Ref call_bootstrap(const char* fn, std::initializer_list<Obj> args);
Module*& bootstrap_module();

// import_ensure_initialized: a module still initialising is waited for, by the importlib module's _lock_unlock_module (with
// one thread the thread initialising it is this one, so the prelude's returns at once: D-33)
bool ensure_initialized(Obj mod, Obj name) {
    // import_ensure_initialized releases the spec before looking up the lock function.
    bool busy = spec_is_initializing(optional_attr(mod, BELLA_NAME("__spec__")).get());
    if (busy) call_bootstrap("_lock_unlock_module", {name});
    return busy;
}

// PyImport_GetModule
Ref get_initialized_module(Obj name) {
    Ref mod = get_module(name);
    if (!mod.get().is_unset() && mod.get() != None()) {
        ensure_initialized(mod.get(), name);
        Ref check = get_module(name);
        if (check.get() != mod.get()) return Ref{};
    }
    return mod;
}

// PyObject_CallMethodObjArgs(IMPORTLIB(interp), fn, ...): CPython's C reaches _find_and_load, _find_and_load_lazy_submodule,
// _handle_fromlist, _lock_unlock_module and _module_repr as attributes of the importlib module at each call, so a program's
// replacement is called and a deleted one is an AttributeError (RL-1066); before the start is over, the runtime's own
Ref call_bootstrap(const char* fn, std::initializer_list<Obj> args) {
    Ref f;
    if (importlib_ready) {
        f = getattr(Obj::of(bootstrap_module()), intern(fn));
    } else {                                     // the start: the bootstrap's namespace as it is, or the intrinsic before it is made
        Obj v = bootstrap_module() != nullptr ? dict_get(bootstrap_module()->dict, Obj::of(intern(fn))) : Obj{};
        f = v.is_unset() ? builtin(fn) : Ref::share(v);
    }
    return invoke(f.get(), args);
}

// PyErr_WarnEx for the import system: the warning goes through the _warnings prelude (runtime/prelude/_warnings.py), imported
// here if the program has not, as the C machinery is always present in CPython; showing it imports the warnings module, as the
// C does, and a program whose closure lacks it stops by name there. The default filters ignore an ImportWarning.
void runtime_warning(const char* category, const std::string& message) {
    Ref msg = str_new(message);
    invoke(warning_function(false), {msg.get(), Obj::of(exception_class(category))});
}
void import_warning(const std::string& message) { runtime_warning("ImportWarning", message); }
// resolve_name: a relative import's absolute name from the importing module's globals
Ref resolve_name(Obj name, Obj globals, std::int64_t level) {
    if (globals.is_unset()) raise_new("KeyError", "'__name__' not in globals");
    if (!is_kind(globals, Kind::Dict)) raise_new("TypeError", "globals must be a dict or a frozendict");
    Dict* g = static_cast<Dict*>(globals.object());
    Ref package = Ref::share(dict_get(g, Obj::of(BELLA_NAME("__package__"))));
    if (package.get() == None()) package = Ref{};
    Ref spec = Ref::share(dict_get(g, Obj::of(BELLA_NAME("__spec__"))));
    if (!package.get().is_unset()) {
        if (as_str(package.get()) == nullptr) raise_new("TypeError", "package must be a string");
        if (!spec.get().is_unset() && spec.get() != None()) {
            Ref parent = getattr(spec.get(), BELLA_NAME("parent"));
            Ref eq = compare(CmpOp::Eq, package.get(), parent.get());
            if (!truth(eq.get())) runtime_warning("DeprecationWarning", "__package__ != __spec__.parent");
        }
    } else if (!spec.get().is_unset() && spec.get() != None()) {
        package = getattr(spec.get(), BELLA_NAME("parent"));
        if (as_str(package.get()) == nullptr) raise_new("TypeError", "__spec__.parent must be a string");
    } else {
        import_warning("can't resolve package from __spec__ or __package__, falling back on __name__ and __path__");
        package = Ref::share(dict_get(g, Obj::of(BELLA_NAME("__name__"))));
        if (package.get().is_unset()) raise_new("KeyError", "'__name__' not in globals");
        if (as_str(package.get()) == nullptr) raise_new("TypeError", "__name__ must be a string");
        if (dict_get(g, Obj::of(BELLA_NAME("__path__"))).is_unset()) {
            const std::string& n = name_arg(package.get())->text;
            std::size_t dot = n.rfind('.');
            if (dot == std::string::npos) raise_new("ImportError", "attempted relative import with no known parent package");
            package = str_new(n.substr(0, dot));
        }
    }
    const std::string& pkg = name_arg(package.get())->text;
    std::size_t last_dot = pkg.size();
    if (last_dot == 0) raise_new("ImportError", "attempted relative import with no known parent package");
    for (std::int64_t up = 1; up < level; ++up) {
        std::size_t dot = pkg.rfind('.', last_dot - 1);
        if (last_dot == 0 || dot == std::string::npos)
            raise_new("ImportError", "attempted relative import beyond top-level package");
        last_dot = dot;
    }
    std::string base = pkg.substr(0, last_dot);
    const std::string& n = name_arg(name)->text;
    return str_new(n.empty() ? base : base + "." + n);
}

// _PyImport_GetAbsName
Ref absolute_name(Obj name, Obj globals, std::int64_t level) {
    if (level > 0) return resolve_name(name, globals, level);
    if (name_arg(name)->text.empty()) raise_new("ValueError", "Empty module name");
    return Ref::share(name);
}

std::int64_t level_value(Obj level) {             // PyLong_AsInt
    std::int64_t v;
    if (is_int(level) && !int_fits_i64(level, v)) raise_new("OverflowError", "Python int too large to convert to C int");
    if (!int_fits_i64(level, v)) raise_new("TypeError", "'" + name_cut(type_of(level)->name, 200) + "' object cannot be interpreted as an integer");
    if (v < INT32_MIN || v > INT32_MAX) raise_new("OverflowError", "Python int too large to convert to C int");
    return v;
}

// _PyModuleSpec_GetFileOrigin: spec.origin when spec.has_location and it is a str
Ref spec_file_origin(Obj spec) {
    Ref has = optional_attr(spec, BELLA_NAME("has_location"));
    if (has.get().is_unset() || !truth(has.get())) return Ref{};
    Ref origin = optional_attr(spec, BELLA_NAME("origin"));
    if (origin.get().is_unset() || as_str(origin.get()) == nullptr) return Ref{};
    return origin;
}

// _PyModule_IsPossiblyShadowing: the module's directory (a package's parent) is sys.path[0]
bool possibly_shadowing(Obj origin) {
    if (origin.is_unset()) return false;
    std::string root = name_arg(origin)->text;
    std::size_t sep = root.rfind('/');
    if (sep == std::string::npos) return false;
    if (root.substr(sep + 1) == "__init__.py") {
        root.resize(sep);
        sep = root.rfind('/');
        if (sep == std::string::npos) return false;
    }
    root.resize(sep);
    return !sys_path_0().empty() && root == sys_path_0();
}

bool is_stdlib_name(Obj name) {                   // sys.stdlib_module_names (the names table)
    const Str* s = as_str(name);
    return s != nullptr && cpython_has("stdlib", s->text);
}

std::string quoted(Obj v) { return name_arg(repr_of(v).get())->text; }
}  // namespace

// ---- the registry the program's main unit hands over ----
void register_modules(std::span<const ModuleEntry> modules, const char* program_dir) {
    for (const ModuleEntry& e : modules) registry()[e.name] = Compiled{e.body, e.origin, e.package, e.kind};
    sys_path_0() = program_dir;
    // sys.path reflects the build (D-18): the program's directory, where the build found its
    // modules; the standard library's entries come with the standard library (step 3b)
    Ref dir = str_new(program_dir);
    Ref path = list_new({dir.get()});
    dict_set(sys_module()->dict, Obj::of(BELLA_NAME("path")), path.get());
}
const std::string& program_directory() { return sys_path_0(); }

Dict* sys_modules() { return interp_modules(); }

// A module CPython's C imports for itself and does without when the import fails (`warnings` when a warning is shown, `io`
// when its source line is read): for the one call below, a module of that name the program does not hold is not found, as
// one that is not installed, where any other import of it stops by name (the author's decision of 2026-11-14, D-27).
namespace {
const std::string*& absent_if_not_held() {
    static const std::string* name = nullptr;
    return name;
}
}  // namespace
Ref i_bella_import_if_held(Obj, Args a) {         // (importer, name): importer(name), builtins.__import__ as the caller read it
    positional_only(a, "_bella_import_if_held", 2, 2);
    struct Scope {
        const std::string* was;
        explicit Scope(const std::string* name) : was(absent_if_not_held()) { absent_if_not_held() = name; }
        ~Scope() { absent_if_not_held() = was; }
    } scope(&name_arg(a.pos(1))->text);
    return invoke(a.pos(0), {a.pos(1)});
}
Ref i_bella_holds(Obj, Args a) {                  // the program holds a module of this name: its own, or the library's, compiled in
    positional_only(a, "_bella_holds", 1, 1);
    auto it = registry().find(name_arg(a.pos(0))->text);
    return Ref::steal(boolean(it != registry().end() && it->second.kind != ModuleKind::Omitted && it->second.kind != ModuleKind::Refused &&
                              it->second.kind != ModuleKind::Unbuilt));
}

// The prelude's primitives for bootstrap.py, which no program can name.
// Question 56 (2026-11-28): writes to sys.path, and the search an import makes after one. CPython's PathFinder walks sys.path
// for a top-level module that no built-in or frozen module answers (Lib/importlib/_bootstrap_external.py:1238-1293) and
// loads the first file an entry's FileFinder finds. A compiled program starts with the program's directory alone, where the
// build looked first (then PYTHONPATH's entries and the standard library, which the list does not show), and while the list
// is that, the registry answers. After a write the live list is searched as CPython's is, on the run's files: the program's
// directory stands for the build's own search; an entry with nothing for the name is passed over, as one that is no str,
// does not exist, or is None in sys.path_importer_cache is; one holding the file the build compiled gives the compiled
// module; any other file stops the program by name, since a compiled program cannot run a module it does not have. Where
// the list no longer holds the program's directory, or an entry after it holds a file for a module the build found
// further on (CPython's list has the standard library's entries there, and a program's entry may come before or after
// them), what CPython finds is not known, and the program stops
namespace {
bool sys_path_as_started(Obj path) {             // the program's directory, once or more, and nothing else
    if (!is_exact_list(path)) return false;
    const std::vector<Obj>& items = static_cast<List*>(path.object())->items;
    if (items.empty()) return false;
    for (Obj e : items)
        if (!is_exact_str(e) || name_arg(e)->text != program_directory()) return false;
    return true;
}
bool same_directory(const std::filesystem::path& a, const std::filesystem::path& b) {
    std::error_code ec;
    return a == b || std::filesystem::equivalent(a, b, ec);
}
struct EntryHit {
    enum { None, File, Portion, Other } kind = None;
    std::filesystem::path file;
    std::string what;
};
// FileFinder.find_spec for a top-level name in one entry: a package's __init__ of each suffix first, then a module of each
// suffix (extensions, source, bytecode, in _get_supported_file_loaders' order); a directory without an __init__ is a
// namespace portion that a module beside it overrides, and the search goes on past it (PathFinder._get_spec), a regular
// module further on winning. An entry that is a file is an archive's for zipimport (E-04)
EntryHit search_entry(const std::string& entry, const std::string& name) {
    namespace fs = std::filesystem;
    static const std::vector<std::string> suffixes = [] {
        std::vector<std::string> out;
        const std::string& listed = name_arg(cpython_doc("imp:extension_suffixes"))->text;
        for (std::size_t at = 0; at <= listed.size();) {
            std::size_t end = listed.find('\n', at);
            if (end == std::string::npos) end = listed.size();
            if (end > at) out.push_back(listed.substr(at, end - at));
            at = end + 1;
        }
        out.push_back(".py");
        out.push_back(".pyc");
        return out;
    }();
    std::error_code ec;
    const fs::path dir = entry.empty() ? fs::path(".") : fs::path(entry);   // '' is the current directory
    const fs::file_status st = fs::status(dir, ec);
    if (ec || !fs::exists(st)) return {};
    if (!fs::is_directory(st)) return {EntryHit::Other, dir, "an entry that is a file, which CPython's zipimport opens (E-04)"};
    const fs::path package = dir / name;
    bool portion = false;
    if (fs::is_directory(package, ec)) {
        for (const std::string& suffix : suffixes)
            if (fs::is_regular_file(package / ("__init__" + suffix), ec)) return {EntryHit::File, package / ("__init__" + suffix), {}};
        portion = true;
    }
    for (const std::string& suffix : suffixes)
        if (fs::is_regular_file(dir / (name + suffix), ec)) return {EntryHit::File, dir / (name + suffix), {}};
    if (portion) return {EntryHit::Portion, package, {}};
    return {};
}
[[noreturn, gnu::cold, gnu::noinline]] void namespace_package(const Str* name, const std::string& directory) {
    throw NotImplemented("importing '" + name->text + "', a namespace package (its directory " + directory +
                         " has no __init__.py: add an empty one; a package spread over several directories is not supported yet)");
}
[[noreturn, gnu::cold, gnu::noinline]] void namespace_portions(const Str* name, const EntryHit& first, std::size_t count) {
    std::string directory = first.file.string();
    if (count > 1) directory += " and " + std::to_string(count - 1) + " more";
    namespace_package(name, directory);
}
void search_changed_path(const Str* name, const Compiled* compiled) {
    Obj path = dict_get(sys_module()->dict, Obj::of(BELLA_NAME("path")));
    // finalize_modules_delete_special clears path before last_traceback, then
    // meta_path. PathFinder._get_spec cannot iterate None in this interval.
    // _py_warnings._formatwarnmsg_impl catches that error from linecache.
    if (path == None() && interpreter_finalizing())
        raise_new("TypeError", "'NoneType' object is not iterable");
    if (!path.is_unset() && sys_path_as_started(path)) return;
    auto stop = [&](const std::string& why) {
        throw NotImplemented("importing '" + name->text + "' with sys.path as the program changed it: " + why + " (spec section 8)");
    };
    auto stop_at = [&](const std::string& why, const std::filesystem::path& where) { stop(why + ", '" + where.string() + "'"); };
    if (path.is_unset() || !is_exact_list(path)) stop("a sys.path that is no list");
    Obj cache = dict_get(sys_module()->dict, Obj::of(BELLA_NAME("path_importer_cache")));
    if (!cache.is_unset() && !is_exact_dict(cache)) stop("a sys.path_importer_cache that is no dict");
    const std::filesystem::path own = program_directory();
    bool found_in_own = false;                   // the build found the module in the program's directory
    if (compiled != nullptr) {
        std::filesystem::path where = std::filesystem::path(compiled->origin).parent_path();
        found_in_own = same_directory(compiled->package ? where.parent_path() : where, own);
    }
    bool seen = false;
    std::size_t portions = 0;                    // a regular module further on overrides all previous portions
    EntryHit first_portion;
    std::vector<Ref> entries;                    // held: a key of the cache compared on the way may run a program's __eq__
    for (Obj e : static_cast<List*>(path.object())->items) entries.push_back(Ref::share(e));
    for (const Ref& held : entries) {
        Obj e = held.get();
        if (as_str(e) == nullptr) continue;      // _get_spec: an entry that is no str is passed over
        if (!is_exact_str(e)) stop("an entry of a subclass of str, whose methods CPython's search calls");
        if (!cache.is_unset()) {
            Obj finder = dict_get(static_cast<Dict*>(cache.object()), e);
            if (finder == None()) continue;      // _path_importer_cache: None, no finder for the entry
            if (!finder.is_unset()) stop("an entry with a finder in sys.path_importer_cache");
        }
        const std::string& entry = name_arg(e)->text;
        if (same_directory(entry.empty() ? std::filesystem::path(".") : std::filesystem::path(entry), own)) {
            if (found_in_own) return;
            seen = true;
            continue;
        }
        EntryHit hit = search_entry(entry, name->text);
        if (hit.kind == EntryHit::None) continue;
        if (hit.kind == EntryHit::Portion) {
            if (++portions == 1) first_portion = hit;
            continue;
        }
        std::error_code ec;
        if (hit.kind == EntryHit::File && compiled != nullptr && std::filesystem::equivalent(hit.file, compiled->origin, ec)) return;
        if (hit.kind == EntryHit::Other) stop_at(hit.what, hit.file);
        stop_at(seen && compiled != nullptr ? "a file the build did not compile, after the program's directory, where CPython's "
                                              "list has the standard library's entries"
                                            : "a file the build did not compile", hit.file);
    }
    if (!seen) stop("the program's directory is no longer on it");
    if (portions && compiled == nullptr) namespace_portions(name, first_portion, portions);
}
}  // namespace
namespace {
// The modules section 4 of the specification excludes whole, which the build does not compile (manifest.toml's [excluded]):
// an import of one stops with the exclusion's id, where another module of the standard library the build does not compile
// is step 3b's. The build says each import of one it sees in the program's text (pipeline/exclusions.py's MODULES, which
// pipeline/tests/test_exclusion_report.py holds equal to this table). tracemalloc is excluded too (E-03), but the manifest
// omits it for warnings, so an import of it finds nothing (D-20)
struct ExcludedModule { std::string_view name, why; };
constexpr std::string_view EXCLUDED_TRACING = "tracing and profiling hooks: interpreter instrumentation, E-03";
constexpr std::string_view EXCLUDED_COMPILING = "a module built on compiling source text at run time: a compiled program has no compiler, E-08";
constexpr ExcludedModule EXCLUDED_MODULES[] = {
    {"bdb", EXCLUDED_TRACING}, {"cProfile", EXCLUDED_TRACING}, {"code", EXCLUDED_COMPILING}, {"doctest", EXCLUDED_COMPILING},
    {"pdb", EXCLUDED_TRACING}, {"profile", EXCLUDED_TRACING}, {"profiling", EXCLUDED_TRACING}, {"pydoc", EXCLUDED_COMPILING},
    {"timeit", EXCLUDED_COMPILING},
};
std::string_view excluded_module(std::string_view name) {
    for (const ExcludedModule& e : EXCLUDED_MODULES)
        if (e.name == name) return e.why;
    return {};
}
}  // namespace
Ref i_bella_find(Obj, Args a) {                  // the registry's (origin, is_package, frozen), or None
    positional_only(a, "_bella_find", 1, 1);
    const Str* name = name_arg(a.pos(0));
    auto it = registry().find(name->text);
    const bool may_be_absent = absent_if_not_held() != nullptr && *absent_if_not_held() == name->text;
    if (it != registry().end() && it->second.kind == ModuleKind::Refused) {   // frozen in CPython: found whatever the path says
        if (may_be_absent) return none_ref();
        throw NotImplemented("importing '" + name->text + "' (a frozen module of CPython's the build does not compile: step 3b)");
    }
    if (name->text == "importlib._bootstrap" || name->text == "importlib._bootstrap_external")
        // CPython's frozen table aliases these to _frozen_importlib's code, and importing one outside importlib's package (which
        // puts the frozen modules in sys.modules under these names) runs a second, uninitialised copy: reached only through a
        // program's own package named importlib, under <frozen importlib.machinery>
        throw NotImplemented("importing '" + name->text + "' as a frozen module of its own (a second copy of the import system, which only a program's own importlib package reaches)");
    if (name->text.find('.') == std::string::npos && (it == registry().end() || it->second.kind != ModuleKind::Frozen))
        search_changed_path(name, it != registry().end() && it->second.kind == ModuleKind::Source ? &it->second : nullptr);   // Question 56
    if (it == registry().end()) {
        if (is_stdlib_name(a.pos(0))) {
            if (may_be_absent) return none_ref();
            if (std::string_view why = excluded_module(name->text); !why.empty())
                throw NotImplemented("importing '" + name->text + "' (" + std::string(why) + ")");
            throw NotImplemented("importing '" + name->text + "' (the standard library: step 3b)");
        }
        return none_ref();
    }
    if (it->second.kind == ModuleKind::Omitted) return none_ref();
    if (it->second.kind == ModuleKind::Unbuilt) {   // a submodule of a library package CPython has and the build does not (RL-1143)
        if (may_be_absent) return none_ref();
        throw NotImplemented("importing '" + name->text + "' (the standard library: step 3b)");
    }
    if (it->second.kind == ModuleKind::Namespace)              // CPython's NamespaceLoader
        namespace_package(name, it->second.origin);
    Ref origin = str_new(it->second.origin);
    return tuple_new({origin.get(), boolean(it->second.package), boolean(it->second.kind == ModuleKind::Frozen)});
}
namespace { Module*& bootstrap_module(); }
// PathFinder.discover's path entry finder (bootstrap_external.py): the specs of the modules the build found in `directory`, named
// `prefix` and one more component each (FileFinder.discover's children), by name, as bootstrap.py's _spec_from_compiled makes them.
// A module's directory is its file's, a package's is the one that holds its own. What the build did not compile is in no list:
// the modules the manifest omits, and CPython's frozen modules the program does not reach (the path finder lists files, whatever
// is frozen). A namespace package's portions are not kept, so whether one lies in the directory is not known: it stops by name,
// as importing it does
Ref i_bella_discover(Obj, Args a) {
    positional_only(a, "_bella_discover", 2, 2);
    const std::string& directory = name_arg(a.pos(0))->text;
    const std::string& prefix = name_arg(a.pos(1))->text;
    std::vector<std::string> names;
    for (const auto& [name, c] : registry()) {
        if (name.size() <= prefix.size() || name.compare(0, prefix.size(), prefix) != 0 || name.find('.', prefix.size()) != std::string::npos)
            continue;
        std::string where;
        switch (c.kind) {
        case ModuleKind::Omitted:
        case ModuleKind::Refused:
        case ModuleKind::Unbuilt: continue;
        case ModuleKind::Namespace:
            throw NotImplemented("discovering the modules of '" + directory + "' beside '" + name + "', a namespace package (step 3b)");
        case ModuleKind::Source:
        case ModuleKind::Frozen: {
            where = c.origin;
            std::size_t sep = where.rfind('/');
            if (sep == std::string::npos) continue;
            if (c.package) {
                where.resize(sep);
                sep = where.rfind('/');
                if (sep == std::string::npos) continue;
            }
            where.resize(sep);
            break;
        }
        }
        if (where == directory) names.push_back(name);
    }
    std::sort(names.begin(), names.end());
    Obj make = dict_get(bootstrap_module()->dict, Obj::of(BELLA_NAME("_spec_from_compiled")));   // the spec an import gives the module
    Ref out = list_new({});
    for (const std::string& n : names) {
        Ref s = str_new(n);
        Obj arg = s.get();
        Ref spec = invoke(make, Args{&arg, 1, nullptr, 0});
        if (spec.get() != None()) list_append(out.get(), spec.get());
    }
    return out;
}
// ---- what the annotationlib shim asks the runtime (`_bella`, docs/staging.md section 6, decision S-1) ----
// A compiler-generated __annotate__ has a second entry point: its annotations evaluated against the globals and cells given, each
// name loaded as its opcode loads it (pipeline/staging/annotations.py writes it, annotate_rt.py has the loads). pipeline/build.py
// compiles a module's entry points into one unit, which defines each and appends it to `_entries`, and the main unit lists them
// with the file, qualified name and first line of the function each belongs to, which the build checked no other code of the
// module shares. A function finds its own by its code; one the build declined stops by name, and so does a function the
// compiler did not generate (CPython rebuilds a function from its __code__), except in FORWARDREF's stand-in below.
namespace {
std::span<const AnnotateEntry>& annotate_entries() {
    static std::span<const AnnotateEntry> table;
    return table;
}
const AnnotateEntry* entry_of(Obj annotate) {
    if (!is_kind(annotate, Kind::PyFunction) || presents_as_builtin(annotate)) return nullptr;
    const Code* code = static_cast<PyFunction*>(annotate.object())->code;
    for (const AnnotateEntry& e : annotate_entries()) {
        if (e.first_line != code->first_line || std::string_view(e.qualname) != code->qualname || std::string_view(e.filename) != code->filename)
            continue;
        if (e.body == nullptr)
            throw NotImplemented(std::string("[P2+] annotationlib: the build declined the entry point of ") + code->qualname + ": " + e.why);
        bool same = code->argcount == 1 && code->posonlyargcount == 1 && code->freevars.size() == e.freevars.size();
        for (std::size_t i = 0; same && i < e.freevars.size(); ++i) same = std::string_view(code->freevars[i]) == e.freevars[i];
        if (!same)       // the build's key found another function: a defect of the compiler's, never an answer
            throw NotImplemented(std::string("annotationlib: the entry point filed under ") + code->qualname + " does not fit the function (its parameters or free variables)");
        return &e;
    }
    return nullptr;
}
const AnnotateEntry& entry_needed(Obj annotate) {
    const AnnotateEntry* e = entry_of(annotate);
    if (e == nullptr)
        throw NotImplemented("[P2+] annotationlib: FORWARDREF and STRING of an annotate function the compiler did not generate re-run its "
                             "__code__ (spec section 3; docs/staging.md, decision S-1)");
    return *e;
}
Module* annotate_rt() {                          // the loads' helpers: a module of the runtime's own, in no sys.modules
    static Module* rt = [] {
        Module* m = new_module("annotate_rt");
        forget_module(m);
        prelude_annotate_rt::module_body(m);
        return m;
    }();
    return rt;
}
Obj entry_function(const AnnotateEntry& e) {     // borrowed: its unit's `_entries` keep it
    static std::vector<std::pair<ModuleBody, Ref>> run;   // each unit runs once, at the first entry point asked of it
    auto it = std::ranges::find(run, e.body, &std::pair<ModuleBody, Ref>::first);
    if (it == run.end()) {
        Module* m = new_module("<annotate entry points>");
        forget_module(m);
        // This is the private unit (including its own builtins), used only for the generated helpers.
        // The evaluator's FrameGuard uses annotate_frame over the globals supplied by annotationlib.
        dict_set(m->dict, Obj::of(BELLA_NAME("__builtins__")), Obj::of(builtins_module()->dict));
        Ref made = list_new({});
        dict_set(m->dict, Obj::of(BELLA_NAME("_rt")), Obj::of(annotate_rt()));
        dict_set(m->dict, Obj::of(BELLA_NAME("_entries")), made.get());
        e.body(m);
        run.emplace_back(e.body, std::move(made));
        it = std::prev(run.end());
    }
    auto* entries = static_cast<List*>(it->second.get().object());
    if (e.index < 0 || static_cast<std::size_t>(e.index) >= entries->items.size())
        throw NotImplemented("annotationlib: an entry point its unit did not define");
    return entries->items[static_cast<std::size_t>(e.index)];
}
Ref i_entry_call(Obj self, Args a) {             // the function annotationlib calls: the entry point, with the globals and cells
    positional_only(a, "__annotate__", 1, 1);
    auto* state = static_cast<Tuple*>(self.object());
    return invoke(state->items[0], {a.pos(0), state->items[1], state->items[2]});
}
// FORWARDREF's stand-in for the re-run of a function the compiler did not generate: the function called with its own globals. When it
// raises NotImplementedError, so does CPython's re-run of a function that supports VALUE only, and CPython then answers VALUE; it is
// raised as it is, with no frame of the stand-in's. Anything else, an answer or another error, needs the re-run against substitute
// globals: [P2+]. An exception that is no Exception goes through, as CPython's `except Exception` lets it
Ref i_value_only_call(Obj self, Args a) {
    positional_only(a, "__annotate__", 1, 1);
    try {
        invoke(self, {a.pos(0)});
    } catch (const PyError& e) {
        if (isinstance(e.exc.get(), exception_class("NotImplementedError")) || !isinstance(e.exc.get(), exception_class("Exception"))) rethrow(e);
    }
    throw NotImplemented("[P2+] annotationlib: FORWARDREF of an annotate function the compiler did not generate, which supports "
                         "VALUE_WITH_FAKE_GLOBALS, re-runs its __code__ (decision S-1)");
}
}  // namespace
void register_annotate_entries(std::span<const AnnotateEntry> entries) { annotate_entries() = entries; }
// transmogrify's `obj.__class__ = ForwardRef` (RefObject.set_class): object_set_class between two classes of the shim whose instances
// have one layout and no dict, every field staying where it is; anything else is a program's __class__ assignment, [P2+]
Ref i_shim_set_class(Obj, Args a) {
    positional_only(a, "set_class", 2, 2);
    Obj obj = a.pos(0);
    if (!is_kind(obj, Kind::Instance) || !is_kind(a.pos(1), Kind::Class))
        throw NotImplemented("[P2+] __class__ assignment (spec section 3): annotationlib's of an object that is not a class's instance");
    auto* inst = static_cast<Instance*>(obj.object());
    auto* to = static_cast<ClassObject*>(a.pos(1).object());
    const ClassObject* from = inst->cls;
    bool same = to->heap_type && from->heap_type && !to->has_dict && !from->has_dict && to->has_weakref == from->has_weakref &&
                to->bases == from->bases && to->slot_fields == from->slot_fields && to->native_fields == from->native_fields &&
                to->promoted_fields == from->promoted_fields && to->field_index == from->field_index && to->shadowed == from->shadowed;
    if (!same) throw NotImplemented("[P2+] __class__ assignment (spec section 3): annotationlib's from '" + from->name + "' to '" + to->name + "', another layout");
    incref(to);                                  // object_set_class: the new type held, then the old one let go of
    inst->cls = to;
    detail::release_type(const_cast<ClassObject*>(from));
    return none_ref();
}
// annotate_freevars(annotate): the names _build_closure pairs with the function's cells, an entry point's or, for a function the
// compiler did not generate, its own code's (FORWARDREF builds the closure before it asks for the stand-in, which reads none of them)
Ref i_shim_annotate_freevars(Obj, Args a) {
    positional_only(a, "annotate_freevars", 1, 1);
    std::span<const char* const> freevars;
    if (const AnnotateEntry* e = entry_of(a.pos(0))) {
        freevars = e->freevars;
    } else if (is_kind(a.pos(0), Kind::PyFunction) && !presents_as_builtin(a.pos(0))) {
        freevars = static_cast<PyFunction*>(a.pos(0).object())->code->freevars;
    } else {
        entry_needed(a.pos(0));
    }
    std::vector<Obj> names;
    names.reserve(freevars.size());
    try {
        for (const char* n : freevars) names.push_back(str_new(n).release());
    } catch (...) {
        for (auto it = names.rbegin(); it != names.rend(); ++it) decref(*it);
        throw;
    }
    return tuple_steal(std::move(names));
}
// annotate_with(annotate, globals, closure=None, argdefs=None, kwdefaults=None, value_only=False): what types.FunctionType(
// annotate.__code__, globals, closure=closure, ...) gives CPython's annotationlib, a function of the format: the entry point called
// with the globals and with the cells by name. An annotate function has no defaults, so argdefs and kwdefaults change nothing. A
// function the compiler did not generate has no entry point: with value_only (FORWARDREF), the stand-in above; otherwise a stop.
Ref i_shim_annotate_with(Obj, Args a) {
    if (a.npos != 2) raise_new("TypeError", "annotate_with() takes 2 positional arguments");
    Obj closure = None();
    bool value_only = false;
    for (std::size_t i = 0; i < a.nkw; ++i) {
        std::string_view k = a.kwnames[i]->text;
        if (k == "closure") closure = a.kw(i);
        else if (k == "value_only") value_only = truth(a.kw(i));
        else if (k != "argdefs" && k != "kwdefaults") raise_new("TypeError", "annotate_with() got an unexpected keyword argument '" + std::string(k) + "'");
    }
    if (value_only && entry_of(a.pos(0)) == nullptr && is_kind(a.pos(0), Kind::PyFunction) && !presents_as_builtin(a.pos(0)))
        return own(new Builtin("__annotate__", i_value_only_call, a.pos(0), Binding::Function));
    const AnnotateEntry& e = entry_needed(a.pos(0));
    Ref cells = dict_new();
    std::size_t given = closure == None() ? 0 : static_cast<Tuple*>(closure.object())->items.size();
    if (closure != None() && !is_kind(closure, Kind::Tuple)) raise_new("TypeError", "closure must be a tuple");
    if (given != e.freevars.size())              // zip(freevars, closure or (), strict=True), as the replay's hook does
        raise_new("ValueError", "zip() argument 2 is " + std::string(given < e.freevars.size() ? "shorter" : "longer") + " than argument 1");
    for (std::size_t i = 0; i < given; ++i)
        dict_set(static_cast<Dict*>(cells.get().object()), Obj::of(N(e.freevars[i])), static_cast<Tuple*>(closure.object())->items[i]);
    Obj fn = entry_function(e);
    Ref state = tuple_new({fn, a.pos(1), cells.get()});
    return own(new Builtin("__annotate__", i_entry_call, state.get(), Binding::Function));
}
Ref i_bella_exec(Obj, Args a) {                  // the compiled body, in the module's namespace
    positional_only(a, "_bella_exec", 2, 2);
    const Str* name = as_str(a.pos(0));          // a name that is no str names no compiled module (RL-1033)
    auto it = name == nullptr ? registry().end() : registry().find(name->text);
    if (it == registry().end() || !is_kind(a.pos(1), Kind::Module))
        throw NotImplemented("executing a module the program does not have compiled");
    auto* m = static_cast<Module*>(a.pos(1).object());
    // exec(code, module.__dict__): globals without __builtins__ get the calling frame's, the dict
    if (dict_get(m->dict, Obj::of(BELLA_NAME("__builtins__"))).is_unset())
        dict_set(m->dict, Obj::of(BELLA_NAME("__builtins__")), Obj::of(builtins_module()->dict));
    // A shim's hooks, as the replay's sitecustomize gives them.
    static const std::unordered_set<std::string_view> shims = {"annotationlib", "codeop"};
    if (shims.contains(name->text)) {
        Ref hooks = own(new Module("_bella"));
        auto* h = static_cast<Module*>(hooks.get().object());
        for (auto [n, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
                 {"annotate_freevars", i_shim_annotate_freevars},
                 {"annotate_with", i_shim_annotate_with}, {"set_class", i_shim_set_class}, {"refuse", i_bella_refuse}}) {
            Ref b = own(new Builtin(n, fn));
            dict_set(h->dict, Obj::of(N(n)), b.get());
        }
        dict_set(m->dict, Obj::of(BELLA_NAME("_bella")), hooks.get());
    }
    note_filled(m);                              // its first names: one of them absent later is one the module deleted
    it->second.body(m);
    return none_ref();
}
// ---- the modules the runtime provides (BuiltinImporter's; manifest: core, mapped) ----
namespace {
Module*& bootstrap_module() {
    static Module* m = nullptr;
    return m;
}
}  // namespace
// A C type the runtime has no instances of yet, or makes itself (types' names for them, a handler's frame, unicodedata's capsule):
// the class, made once, whichever asks first
ClassObject* no_instances_yet(const char* name, const char* module) {
    ClassObject* c = builtin_class(name);
    if (c->cls == nullptr) builtin_type(name, {types().object});
    if (module != nullptr) {
        Obj text = Obj::of(intern(module));
        c->attrs.set(BELLA_NAME("__module__"), text);
    }
    return c;
}
namespace {
// _types (Modules/_typesmodule.c): the types without a builtin name. A type with no instances yet
// (a generator, a code object: step 3b, E-02) exists as a class, as `types` needs it; what CPython
// has of it and the runtime does not is refused by the names table.
void fill_types(Module* m) {
    Types& t = types();
    Dict* d = m->dict;
    auto put = [d](const char* n, ClassObject* c) { dict_set(d, Obj::of(N(n)), Obj::of(c)); };
    dict_set(d, Obj::of(BELLA_NAME("__doc__")), Obj::of(BELLA_NAME("Define names for built-in types.")));
    put("AsyncGeneratorType", t.async_generator);
    put("BuiltinFunctionType", t.builtin);
    put("BuiltinMethodType", t.builtin);
    put("CapsuleType", no_instances_yet("PyCapsule"));
    put("CellType", t.cell);
    put("ClassMethodDescriptorType", t.classmethod_descriptor);
    put("CodeType", no_instances_yet("code"));
    put("CoroutineType", t.coroutine);
    put("EllipsisType", t.ellipsis);
    put("FrameLocalsProxyType", no_instances_yet("FrameLocalsProxy"));
    put("FrameType", no_instances_yet("frame"));
    put("FunctionType", t.function);
    put("GeneratorType", t.generator);
    dict_set(d, Obj::of(BELLA_NAME("GenericAlias")), dict_get(bootstrap_module()->dict, Obj::of(BELLA_NAME("GenericAlias"))));
    put("GetSetDescriptorType", t.getset_descriptor);
    put("LambdaType", t.function);
    put("LazyImportType", t.lazy_import);
    put("MappingProxyType", t.mappingproxy);
    put("MemberDescriptorType", t.member_descriptor);
    put("MethodDescriptorType", t.method_descriptor);
    put("MethodType", t.method);
    put("MethodWrapperType", t.method_wrapper);
    put("ModuleType", t.module);
    put("NoneType", t.none);
    put("NotImplementedType", t.notimplemented);
    dict_set(d, Obj::of(BELLA_NAME("SimpleNamespace")), dict_get(bootstrap_module()->dict, Obj::of(BELLA_NAME("SimpleNamespace"))));
    put("TracebackType", t.traceback);
    dict_set(d, Obj::of(BELLA_NAME("UnionType")), dict_get(bootstrap_module()->dict, Obj::of(BELLA_NAME("Union"))));
    put("WrapperDescriptorType", t.wrapper_descriptor);
}
struct NativeModule {
    void (*fill)(Module*);
    void (*exec)(Module*) = nullptr;             // after publication in sys.modules (Py_mod_exec)
    bool executing_or_done = false;
    Module* made = nullptr;
    bool handed = false;                         // given out by _imp.create_builtin, after which another call is a second object
};
std::unordered_map<std::string, NativeModule>& native_registry() {
    static std::unordered_map<std::string, NativeModule> table{{"_types", {fill_types}}, {"_abc", {fill_abc}}, {"itertools", {fill_itertools}}, {"_operator", {fill_operator}}, {"_thread", {fill_thread}}, {"_collections", {fill_collections}}, {"_string", {fill_string}}, {"_stat", {fill_stat}}, {"_functools", {fill_functools}}, {"errno", {fill_errno}}, {"posix", {fill_posix}}, {"_sre", {fill_sre}}, {"_weakref", {fill_weakref}}, {"_codecs", {fill_codecs}}, {"_io", {fill_io}}, {"pwd", {fill_pwd}}, {"grp", {fill_grp}}, {"_locale", {fill_locale}}, {"zlib", {fill_zlib}}, {"_ast", {fill_ast}}, {"_typing", {fill_typing}}, {"_json", {fill_json}}, {"binascii", {fill_binascii}}, {"_struct", {fill_struct}}, {"time", {fill_time}}, {"_math_integer", {fill_math_integer}}, {"math", {fill_math}}, {"cmath", {fill_cmath}}, {"unicodedata", {fill_unicodedata}}, {"_md5", {fill_md5}}, {"_sha1", {fill_sha1}}, {"_sha2", {fill_sha2}},
        {"_sha3", {fill_sha3}}, {"_blake2", {fill_blake2}}, {"_hmac", {fill_hmac}}, {"_csv", {fill_csv}}, {"_contextvars", {fill_contextvars}}, {"_bisect", {fill_bisect}}, {"_random", {fill_random}}, {"_statistics", {fill_statistics}}, {"_heapq", {fill_heapq}}, {"_opcode", {fill_opcode}}, {"_warnings", {fill_warnings}}, {"_tokenize", {fill_tokenize}}, {"_suggestions", {fill_suggestions}}, {"_imp", {fill_imp}}, {"atexit", {fill_atexit}}, {"_signal", {fill_signal}}, {"gc", {fill_gc}}, {"_decimal", {fill_decimal}}, {"_datetime", {fill_datetime}},
        {"_asyncio", {fill_asyncio, exec_asyncio}}, {"_posixsubprocess", {fill_posixsubprocess}}, {"_interpreters", {fill_interpreters}},
        {"_queue", {fill_queue}}, {"select", {fill_select}}, {"_socket", {fill_socket}}};
    return table;
}
}  // namespace
Module* native_module_made(const char* name) {  // a built-in module if it was ever created, without creating it
    auto it = native_registry().find(name);
    return it == native_registry().end() ? nullptr : it->second.made;
}
std::vector<Module*> made_native_modules() {
    std::vector<Module*> out;
    for (const auto& [name, entry] : native_registry())
        if (entry.made != nullptr) out.push_back(entry.made);
    return out;
}
// PyErr_ResourceWarning(source, 1, message): _warnings.warn(message, ResourceWarning, 1, source), for a prelude that finalizes
// something left open. The C machinery needs no import, so on the way out, when an import statement fails as CPython's does,
// the module is asked as it stands; one that was never made has CPython's own filters (init_filters), which ignore a
// ResourceWarning, so nothing is to be done. What warn raises (a warning the filters made an error) is the caller's.
Ref i_resource_warning(Obj, Args a) {
    positional_only(a, "_resource_warning", 2, 2);
    if (shutting_down() && native_module_made("_warnings") == nullptr) return none_ref();
    // the function the runtime kept, on the way out as anywhere: what the program put under the module's name is not asked (RL-625)
    invoke(warning_function(false), {a.pos(0), Obj::of(exception_class("ResourceWarning")), Obj::small(1), a.pos(1)});
    return none_ref();
}
// ---- a built-in module written in Python (pipeline/build.py, NATIVE_IN_PYTHON) ----
// _PyObject_IsUniquelyReferenced of what an attribute holds: the attribute's count, and this read's
Ref i_held_once(Obj, Args a) {
    positional_only(a, "_held_once", 2, 2);
    Ref value = state_get(a.pos(0), intern(name_arg(a.pos(1))->text));
    return Ref::steal(boolean(value.get().is_object() && value.get().object()->refs == 2));
}
// _holders(x): how many hold x, as the runtime counts them; a prelude compares two counts taken the same way, before and
// after a call (a view a buffered stream handed its raw stream, which the raw stream may have kept)
Ref i_holders(Obj, Args a) {
    positional_only(a, "_holders", 1, 1);
    return Ref::steal(Obj::small(a.pos(0).is_object() ? static_cast<std::int64_t>(a.pos(0).object()->refs) : 0));
}
Ref i_tuple_set(Obj, Args a) {                   // PyTuple_SET_ITEM and the Py_DECREF of what was there
    positional_only(a, "_tuple_set", 3, 3);
    auto* tuple = static_cast<Tuple*>(a.pos(0).object());
    tuple->hash = -1;                            // _PyTuple_Recycle: the hash was that of the items it had (RL-574)
    auto& slot = tuple->items[static_cast<std::size_t>(a.pos(1).small_value())];
    incref(a.pos(2));
    decref(std::exchange(slot, a.pos(2)));
    return none_ref();
}
Ref i_keyword_suggestion(Obj, Args a) {
    positional_only(a, "_keyword_suggestion", 2, 2);
    std::vector<std::string> known;
    for (Obj n : static_cast<Tuple*>(a.pos(0).object())->items) known.push_back(name_arg(n)->text);
    std::string s = keyword_suggestion(name_arg(a.pos(1))->text, known);
    return s.empty() ? none_ref() : str_new(s);
}
// _PyArg_UnpackKeywords (Python/getargs.c) for the preludes' clinic functions: _unpack_keywords(fname, names, posonly, minpos,
// maxpos, minkw, args, kwds, absent) answers a list with one slot per name, `absent` where nothing was given, and raises the C's
// TypeErrors in its order: the counts, then each slot in order (a missing required argument where it stands), then an argument
// given by name and position, then the first unexpected keyword with _Py_CalculateSuggestions' hint. `names` lists every
// parameter, the first `posonly` positional-only; minkw counts the required keyword-only ones.
Ref i_cpython_table(Obj, Args a) {               // a row of the names table (tools/cpython_names.py), the pin's build constants among them
    positional_only(a, "_cpython_table", 1, 1);
    Obj doc = cpython_doc(name_arg(a.pos(0))->text);
    return doc == None() ? none_ref() : Ref::share(doc);
}
Ref i_source_hash(Obj, Args a) {                 // _imp.source_hash: _Py_KeyedHash's 8 bytes in the machine's order (little-endian here)
    positional_only(a, "_source_hash", 2, 2);
    auto key = static_cast<std::uint64_t>(static_cast<std::int64_t>(index_value(a.pos(0))));   // the C long's bits, a negative key wrapping
    const std::string& data = bytes_data(a.pos(1));
    std::uint64_t h = keyed_hash(key, reinterpret_cast<const unsigned char*>(data.data()), data.size());
    std::string out(8, '\0');
    for (int i = 0; i < 8; ++i) out[static_cast<std::size_t>(i)] = static_cast<char>((h >> (8 * i)) & 0xff);
    return bytes_new(out);
}
Ref i_is_c_type(Obj, Args a) {                   // whether an object's type is CPython's (a static type, a prelude's presented class), not a class of the program's
    positional_only(a, "_is_c_type", 1, 1);
    return Ref::steal(boolean(c_type(type_of(a.pos(0)))));
}
Ref i_as_double(Obj, Args a) {                   // PyFloat_AsDouble for a prelude: a float, __float__ (None included: not callable), __index__
    positional_only(a, "_as_double", 1, 1);
    return float_ref(float_as_double(a.pos(0)));
}
namespace {
// A C function's calling convention, checked before its body runs (Objects/methodobject.c): METH_O's cfunction_vectorcall_O refuses
// keywords and then any count but one, and gives the argument; METH_FASTCALL's refuses keywords and the clinic's
// _PyArg_CheckPositional the count. `qualname` is _PyObject_FunctionStr's (the module's name, or the type's, before the function's),
// `name` the clinic's own. A prelude hands them its function's *args and **kwds (RL-439: once here, not typed again in each file)
const std::vector<Obj>& convention_args(Obj v) {
    if (!is_kind(v, Kind::Tuple)) throw NotImplemented("a primitive of the runtime handed a '" + type_of(v)->name + "' object where it takes a tuple");
    return static_cast<Tuple*>(v.object())->items;
}
void no_keywords(const std::string& qualname, Obj kwds) {
    if (!is_kind(kwds, Kind::Dict)) throw NotImplemented("a primitive of the runtime handed a '" + type_of(kwds)->name + "' object where it takes a dict");
    if (static_cast<Dict*>(kwds.object())->used != 0) raise_new("TypeError", qualname + "() takes no keyword arguments");
}
Ref i_cfunction_o(Obj, Args a) {                 // (qualname, args, kwds) -> the one argument
    positional_only(a, "_cfunction_o", 3, 3);
    const std::string& qualname = name_arg(a.pos(0))->text;
    const auto& args = convention_args(a.pos(1));
    no_keywords(qualname, a.pos(2));
    if (args.size() != 1) raise_new("TypeError", qualname + "() takes exactly one argument (" + std::to_string(args.size()) + " given)");
    return Ref::share(args[0]);
}
Ref i_cfunction_fastcall(Obj, Args a) {          // (qualname, name, args, kwds, low, high) -> None
    positional_only(a, "_cfunction_fastcall", 6, 6);
    const std::string& qualname = name_arg(a.pos(0))->text;
    const std::string& name = name_arg(a.pos(1))->text;
    const std::size_t nargs = convention_args(a.pos(2)).size();
    no_keywords(qualname, a.pos(3));
    const auto low = static_cast<std::size_t>(index_value(a.pos(4))), high = static_cast<std::size_t>(index_value(a.pos(5)));
    auto plural = [](std::size_t n) { return n == 1 ? "" : "s"; };
    if (nargs < low)
        raise_new("TypeError", name + " expected " + (low == high ? "" : "at least ") + std::to_string(low) + " argument" + plural(low) +
                                   ", got " + std::to_string(nargs));
    if (nargs > high)
        raise_new("TypeError", name + " expected " + (low == high ? "" : "at most ") + std::to_string(high) + " argument" + plural(high) +
                                   ", got " + std::to_string(nargs));
    return none_ref();
}
}  // namespace
Ref i_unpack_keywords(Obj, Args a) {
    positional_only(a, "_unpack_keywords", 9, 9);
    const std::string fname = name_arg(a.pos(0))->text;
    const auto& names = static_cast<Tuple*>(a.pos(1).object())->items;
    auto posonly = static_cast<std::size_t>(index_value(a.pos(2)));
    auto minpos = static_cast<std::size_t>(index_value(a.pos(3)));
    auto maxpos = static_cast<std::size_t>(index_value(a.pos(4)));
    auto minkw = static_cast<std::size_t>(index_value(a.pos(5)));
    const auto& args = static_cast<Tuple*>(a.pos(6).object())->items;
    auto* kwds = static_cast<Dict*>(a.pos(7).object());
    Obj absent = a.pos(8);
    std::size_t nargs = args.size(), nkwargs = kwds->used, maxargs = names.size();
    std::size_t reqlimit = minkw ? maxpos + minkw : minpos, minposonly = std::min(posonly, minpos);
    auto plural = [](std::size_t n) { return n == 1 ? "" : "s"; };
    if (nargs + nkwargs > maxargs)
        raise_new("TypeError", fname + "() takes at most " + std::to_string(maxargs) + " " + (nargs == 0 ? "keyword " : "") + "argument" + plural(maxargs) +
                                   " (" + std::to_string(nargs + nkwargs) + " given)");
    if (nargs > maxpos) {
        if (maxpos == 0) raise_new("TypeError", fname + "() takes no positional arguments");
        raise_new("TypeError", fname + "() takes " + (minpos < maxpos ? "at most " : "exactly ") + std::to_string(maxpos) + " positional argument" + plural(maxpos) +
                                   " (" + std::to_string(nargs) + " given)");
    }
    if (nargs < minposonly)
        raise_new("TypeError", fname + "() takes " + (minposonly < maxpos ? "at least " : "exactly ") + std::to_string(minposonly) + " positional argument" + plural(minposonly) +
                                   " (" + std::to_string(nargs) + " given)");
    std::vector<Obj> buf(maxargs, absent);
    for (std::size_t i = 0; i < nargs; ++i) buf[i] = args[i];
    std::size_t left = nkwargs;
    for (std::size_t i = std::max(nargs, posonly); i < maxargs; ++i) {
        Obj current;
        if (left) current = dict_get(kwds, names[i]);
        else if (i >= reqlimit) break;
        if (!current.is_unset()) {
            buf[i] = current;
            --left;
        } else if (i < minpos || (maxpos <= i && i < reqlimit)) {
            raise_new("TypeError", fname + "() missing required argument '" + name_arg(names[i])->text + "' (pos " + std::to_string(i + 1) + ")");
        }
    }
    if (left > 0) {
        for (std::size_t i = posonly; i < nargs; ++i)
            if (!dict_get(kwds, names[i]).is_unset())
                raise_new("TypeError", "argument for " + fname + "() given by name ('" + name_arg(names[i])->text + "') and position (" + std::to_string(i + 1) + ")");
        std::vector<std::string> known;
        for (std::size_t i = posonly; i < maxargs; ++i) known.push_back(name_arg(names[i])->text);
        for (const auto& e : kwds->entries) {
            if (e.key.is_unset()) continue;
            if (as_str(e.key) == nullptr) raise_new("TypeError", "keywords must be strings");
            const std::string& keyword = name_arg(e.key)->text;
            if (std::find(known.begin(), known.end(), keyword) != known.end()) continue;
            std::string suggestion = keyword_suggestion(keyword, known);
            raise_new("TypeError", fname + "() got an unexpected keyword argument '" + keyword + "'" + (suggestion.empty() ? "" : ". Did you mean '" + suggestion + "'?"));
        }
        raise_new("TypeError", "invalid keyword argument for " + fname + "()");
    }
    std::vector<Ref> kept;
    for (Obj v : buf) kept.push_back(Ref::share(v));
    Ref out = list_new({});
    for (Ref& v : kept) list_append(out.get(), v.get());
    return out;
}
// The file runs in a namespace of its own, which its functions keep as their globals, so that the
// module a program sees has CPython's names and nothing else; nothing clears that namespace at exit.
namespace {
// The two native module hooks that supply only the deprecated __version__.
// Keep their static code identities, never a borrowed function or a module name.
const Code* zlib_getattr = nullptr;
const Code* decimal_getattr = nullptr;
Ref i_bella_module_set(Obj self, Args a) {        // (name, value): PyModule_Add on the module the prelude fills, after its import
    positional_only(a, "_bella_module_set", 2, 2);
    dict_set(static_cast<Module*>(self.object())->dict, a.pos(0), a.pos(1));
    return none_ref();
}
void fill_in_python(Module* m, const char* name, const char* types_module, Ref (*body)(Module*),
                    std::initializer_list<std::pair<const char*, NativeFn>> primitives,
                    std::span<const std::pair<const char*, NativeFn>> more = {}) {
    Module* ns = new_module(name);
    forget_module(ns);
    {                                            // tp_alloc: what a type's __new__ makes its instance with, in every such file
        Ref alloc = own(new Builtin("_bella_new_instance", i_bella_new_instance));
        dict_set(ns->dict, Obj::of(BELLA_NAME("_bella_new_instance")), alloc.get());
        Ref state_read = own(new Builtin("_bella_state_get", i_bella_state_get));   // a C function's read and store of its struct's field
        dict_set(ns->dict, Obj::of(BELLA_NAME("_bella_state_get")), state_read.get());       // where the name is a value (RL-507)
        Ref state_store = own(new Builtin("_bella_state_set", i_bella_state_set));
        dict_set(ns->dict, Obj::of(BELLA_NAME("_bella_state_set")), state_store.get());
        Ref setter = own(new Builtin("_bella_module_set", i_bella_module_set, Obj::of(m), Binding::Function));   // PyModule_Add, later
        dict_set(ns->dict, Obj::of(BELLA_NAME("_bella_module_set")), setter.get());
        Ref unpack = own(new Builtin("_unpack_keywords", i_unpack_keywords));   // _PyArg_UnpackKeywords, in every such file
        dict_set(ns->dict, Obj::of(BELLA_NAME("_unpack_keywords")), unpack.get());
        Ref meth_o = own(new Builtin("_cfunction_o", i_cfunction_o));   // the calling conventions' checks, in every such file (RL-439)
        dict_set(ns->dict, Obj::of(BELLA_NAME("_cfunction_o")), meth_o.get());
        Ref fastcall = own(new Builtin("_cfunction_fastcall", i_cfunction_fastcall));
        dict_set(ns->dict, Obj::of(BELLA_NAME("_cfunction_fastcall")), fastcall.get());
        Ref index = own(new Builtin("_number_index", i_number_index));   // PyNumber_Index, with its messages, in every such file
        dict_set(ns->dict, Obj::of(BELLA_NAME("_number_index")), index.get());
        Ref as_double = own(new Builtin("_as_double", i_as_double));   // PyFloat_AsDouble, with its messages, in every such file
        dict_set(ns->dict, Obj::of(BELLA_NAME("_as_double")), as_double.get());
        Ref c_type = own(new Builtin("_is_c_type", i_is_c_type));   // a C type under the object, not a class of the program's
        dict_set(ns->dict, Obj::of(BELLA_NAME("_is_c_type")), c_type.get());
        Ref suggest = own(new Builtin("_keyword_suggestion", i_keyword_suggestion));   // _Py_CalculateSuggestions, in every such file
        dict_set(ns->dict, Obj::of(BELLA_NAME("_keyword_suggestion")), suggest.get());
        Ref special = own(new Builtin("_lookup_special", i_lookup_special));   // _PyObject_LookupSpecial, in every such file: a special
        dict_set(ns->dict, Obj::of(BELLA_NAME("_lookup_special")), special.get());       // method is the type's, bound, whatever a metaclass says (RL-629)
        Ref slot = own(new Builtin("_has_slot", i_has_slot));   // a type's slot and what its MRO holds, read as the C reads them:
        dict_set(ns->dict, Obj::of(BELLA_NAME("_has_slot")), slot.get());   // no attribute of a class is asked, so no metaclass answers (RL-644)
        Ref of_type = own(new Builtin("_type_lookup", i_type_lookup));
        dict_set(ns->dict, Obj::of(BELLA_NAME("_type_lookup")), of_type.get());
        Ref as_is = own(new Builtin("_raise_as_is", i_raise_as_is));   // a pending error goes on as it is, after work the C did meanwhile
        dict_set(ns->dict, Obj::of(BELLA_NAME("_raise_as_is")), as_is.get());
        for (auto [n, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
                 {"_arg_type", i_arg_type}, {"_parsed_argument_message", i_parsed_argument_message},
                 {"_set_context", i_set_context}, {"_type_name", i_type_name}, {"_class_name", i_class_name},
                 {"_class_fullname", i_class_fullname}, {"_type_fullname", i_type_fullname}, {"_own_dict", i_own_dict},
                 {"_tp_init_is", i_tp_init_is}, {"_tp_new_is", i_tp_new_is}, {"_is_view", i_is_view}, {"_view_ok", i_view_ok}, {"_view_target", i_view_target}, {"_view_of_memory", i_view_of_memory}, {"_holders", i_holders}, {"_buffer_export", i_buffer_export}, {"_sequence_size", i_sequence_size},
                 {"_sequence_repeat", i_sequence_repeat}, {"_star_tuple", i_star_tuple}}) {
            Ref b = own(new Builtin(n, fn));     // a chained error's context, and a type's name as the C has it (RL-759, RL-767)
            dict_set(ns->dict, Obj::of(intern(n)), b.get());
        }
        Ref repr_text = own(new Builtin("_repr_text", i_repr_text));   // %R and %S: the characters of what a __repr__ or a __str__
        dict_set(ns->dict, Obj::of(BELLA_NAME("_repr_text")), repr_text.get());   // returned, an exact str (RL-748's class)
        Ref str_text = own(new Builtin("_str_text", i_str_text));
        dict_set(ns->dict, Obj::of(BELLA_NAME("_str_text")), str_text.get());
        Ref own_data = own(new Builtin("_own_data", i_own_data));   // an argument's own data, as the C reads it: nothing of a
        dict_set(ns->dict, Obj::of(BELLA_NAME("_own_data")), own_data.get());   // subclass is called (RL-698)
        Ref buffer_bytes = own(new Builtin("_buffer_bytes", i_buffer_bytes));
        dict_set(ns->dict, Obj::of(BELLA_NAME("_buffer_bytes")), buffer_bytes.get());
        Ref next_hashed = own(new Builtin("_dict_next_hashed", i_dict_next_hashed));   // a dict's entry with its stored hash, and an
        dict_set(ns->dict, Obj::of(BELLA_NAME("_dict_next_hashed")), next_hashed.get());       // insert by it (RL-710)
        Ref set_hashed = own(new Builtin("_dict_set_hashed", i_dict_set_hashed));
        dict_set(ns->dict, Obj::of(BELLA_NAME("_dict_set_hashed")), set_hashed.get());
    }
    for (auto [primitive, fn] : primitives) {
        Ref b = own(new Builtin(primitive, fn));
        dict_set(ns->dict, Obj::of(N(primitive)), b.get());
    }
    for (auto [primitive, fn] : more) {
        Ref b = own(new Builtin(primitive, fn));
        dict_set(ns->dict, Obj::of(N(primitive)), b.get());
    }
    if (body == prelude_collections::module_body) put_deque_methods(ns->dict);
    if (body == prelude_itertools::module_body) put_itertools_types(ns->dict);
    body(ns);
    if (body == prelude_contextvars::module_body) put_context_methods(ns);
    if (Obj intr = dict_get(ns->dict, Obj::of(BELLA_NAME("__intrinsics__"))); !intr.is_unset())   // what the runtime calls by name, not the module's
        for (Obj n : static_cast<List*>(intr.object())->items) dict_set(intrinsics(), n, dict_get(ns->dict, n));
    if (Obj hidden = dict_get(ns->dict, Obj::of(BELLA_NAME("__hidden_classes__"))); !hidden.is_unset())   // a C type of no module's namespace
        for (Obj n : static_cast<List*>(hidden.object())->items) {                               // (_typing._ConstEvaluator): its own module
            auto* c = static_cast<ClassObject*>(dict_get(ns->dict, n).object());
            const Obj* own = c->attrs.find(BELLA_NAME("__module__"));
            present_native_class(c, own != nullptr && as_str(*own) != nullptr ? name_arg(*own)->text : std::string(types_module));
            // no tp_new of its own: type_ready_set_new gives it its base's, which over object is object_new unless the flags
            // say DISALLOW_INSTANTIATION (decimal's SignalDictMixin); over another C type it is that one's, none here (odict_keys)
            auto flags = cpython_type_number("flags", c);
            bool object_new_inherited = flags && !(*flags & (1 << 7)) && c->bases.size() == 1 && c->bases[0] == types().object;
            c->disallow_instantiation = cpython_attribute_kind(c, "__new__").empty() && !object_new_inherited;
        }
    Obj python_classes = dict_get(ns->dict, Obj::of(BELLA_NAME("__python_classes__")));   // a class CPython's C makes with Python
    auto made_in_python = [&](Obj n) {                                                        // code (_decimal's DecimalTuple, a
        if (python_classes.is_unset()) return false;                                          // namedtuple): exported as it is
        for (Obj p : static_cast<List*>(python_classes.object())->items)
            if (name_arg(p)->text == name_arg(n)->text) return true;
        return false;
    };
    for (Obj n : static_cast<List*>(dict_get(ns->dict, Obj::of(BELLA_NAME("__all__"))).object())->items) {
        Obj v = dict_get(ns->dict, n);
        if (is_kind(v, Kind::Class) && !c_type(static_cast<ClassObject*>(v.object())) && !made_in_python(n)) {   // a class may have two names
            auto* c = static_cast<ClassObject*>(v.object());
            const Obj* own = c->attrs.find(BELLA_NAME("__module__"));   // the class statement's __module__ is the file's name; the type's is its tp_name's
            if (own != nullptr && as_str(*own) != nullptr && name_arg(*own)->text == name && std::string_view(name) != types_module)
                c->set_attr(BELLA_NAME("__module__"), Obj::of(intern(types_module)));
            present_native_class(c, types_module);
            if (auto flags = cpython_type_number("flags", c); flags && (*flags & (1 << 7)))    // Py_TPFLAGS_DISALLOW_INSTANTIATION
                c->disallow_instantiation = true;                                               // (_md5.md5, _hmac.HMAC): made by a function alone
        }
        if (is_kind(v, Kind::PyFunction)) {
            v.object()->cls = types().builtin;
            if (name_arg(n)->text == "__getattr__") {
                if (body == prelude_zlib::module_body) zlib_getattr = as_function(v)->code;
                if (body == prelude_decimal::module_body) decimal_getattr = as_function(v)->code;
            }
        }
        dict_set(m->dict, n, v);
    }
    if (Obj doc = cpython_doc(name); doc != None())   // the module's docstring is CPython's; an empty row says CPython has None
        dict_set(m->dict, Obj::of(BELLA_NAME("__doc__")), name_arg(doc)->text.empty() ? None() : doc);
}
}  // namespace
Ref i_save_next(Obj, Args);                      // ops.cpp: save tp_iternext for a loop in a prelude
void fill_itertools(Module* m) {
    fill_in_python(m, "itertools", "itertools", prelude_itertools::module_body,
                   {{"_save_next", i_save_next}, {"_number_index", i_number_index}, {"_held_once", i_held_once}, {"_tuple_set", i_tuple_set}, {"_keyword_suggestion", i_keyword_suggestion},
                    {"_tp_name", i_tp_name}});
}
// _weakref's primitives: the object model's lists (object.hpp), as the prelude's file reads them
namespace {
WeakKind weak_kind_of(Obj k) { return static_cast<WeakKind>(k.small_value()); }
Ref i_weak_supported(Obj, Args a) {              // _PyType_SUPPORTS_WEAKREFS
    positional_only(a, "_weak_supported", 1, 1);
    return Ref::steal(boolean(type_of(a.pos(0))->has_weakref));
}
Ref i_weak_basic(Obj, Args a) {
    positional_only(a, "_weak_basic", 2, 2);
    Object* found = weak_basic(a.pos(0).object(), weak_kind_of(a.pos(1)));
    return found == nullptr ? none_ref() : Ref::share(Obj::of(found));
}
Ref i_weak_link(Obj, Args a) {
    positional_only(a, "_weak_link", 4, 4);
    weak_link(a.pos(0).object(), a.pos(1).object(), a.pos(2) == None() ? Obj{} : a.pos(2), weak_kind_of(a.pos(3)));
    return none_ref();
}
Ref i_weak_get(Obj, Args a) {
    positional_only(a, "_weak_get", 1, 1);
    if (!a.pos(0).is_object()) return none_ref();
    Object* target = weak_target(weak_record(a.pos(0).object()));
    return target == nullptr ? none_ref() : Ref::share(Obj::of(target));
}
Ref weak_callback_member(Obj self) {
    WeakRecord* r = weak_record(self.object());
    return r == nullptr || r->callback == 0 ? none_ref() : Ref::share(Obj::of(reinterpret_cast<const Object*>(r->callback)));
}
Ref i_weak_list(Obj, Args a) {
    positional_only(a, "_weak_list", 1, 1);
    Ref out = list_new({});
    if (a.pos(0).is_object())
        if (auto* list = weak_list(a.pos(0).object()))
            for (WeakRecord* r : *list)
                if (r->holder->refs > 0) list_append(out.get(), Obj::of(r->holder));
    return out;
}
}  // namespace
Ref i_hash_of(Obj, Args a);                       // below
Ref i_class_reference_hash(Obj, Args a);          // below
// _PyDict_DelItemIf's two halves, for a prelude whose test of the value runs no code of the program's between them: the entry
// of a key by a hash already taken, in one lookup, as (index, value) or None; and the entry at an index gone with nothing
// compared, as delitem_common lets go of it (review A35, RL-787)
Ref i_find_hashed(Obj, Args a) {                 // (dict, key, hash)
    positional_only(a, "_find_hashed", 3, 3);
    auto* d = static_cast<Dict*>(a.pos(0).object());
    std::int64_t h = 0;
    int_fits_i64(a.pos(2), h);
    if (d->indices.empty()) return none_ref();
    auto [slot, ix] = detail::probe(d, a.pos(1), h);
    if (ix < 0) return none_ref();
    Ref index = int_from_i64(ix);
    return tuple_new({index.get(), d->entries[static_cast<std::size_t>(ix)].value});
}
Ref i_del_at(Obj, Args a) {                      // (dict, index)
    positional_only(a, "_del_at", 2, 2);
    auto* d = static_cast<Dict*>(a.pos(0).object());
    std::int64_t ix = 0;
    int_fits_i64(a.pos(1), ix);
    (void)d->entries.at(static_cast<std::size_t>(ix));   // an index past the table is the runtime's error, not a stray read
    auto [key, value] = dict_remove_at(d, static_cast<std::size_t>(ix));
    decref(key);
    decref(value);
    return none_ref();
}
void fill_weakref(Module* m) {                   // the types are named for `weakref`, as CPython's are
    fill_in_python(m, "_weakref", "weakref", prelude_weakref::module_body,
                   {{"_hash_of", i_hash_of}, {"_find_hashed", i_find_hashed}, {"_del_at", i_del_at}, {"_class_reference_hash", i_class_reference_hash},
                    {"_number_index", i_number_index}, {"_lookup_special", i_lookup_special}, {"_tp_name", i_tp_name}, {"_weak_supported", i_weak_supported},
                    {"_weak_basic", i_weak_basic}, {"_weak_link", i_weak_link}, {"_weak_get", i_weak_get}, {"_weak_list", i_weak_list}});
    for (const char* n : {"ProxyType", "CallableProxyType"}) {
        auto* c = static_cast<ClassObject*>(dict_get(m->dict, Obj::of(N(n))).object());
        c->forwards_attributes = true;
        c->weak_proxy = true;
        c->disallow_instantiation = true;        // no tp_new: only proxy() makes one
    }
    auto* ref = static_cast<ClassObject*>(dict_get(m->dict, Obj::of(BELLA_NAME("ReferenceType"))).object());
    auto* member = new GetSet("__callback__", ref, weak_callback_member, nullptr);   // PyMemberDef in CPython
    member->cls = types().member_descriptor;
    ref->attrs.set(BELLA_NAME("__callback__"), Obj::of(member));
}
// the one thread (a lock's wait is the signal core's: _signals("wait"), runtime/src/signals.cpp)
Ref i_thread_ident(Obj, Args a) {
    positional_only(a, "_thread_ident", 0, 0);
    return int_from_i64(static_cast<std::int64_t>(pthread_self()));
}
Ref i_native_thread_id(Obj, Args a) {
    positional_only(a, "_native_thread_id", 0, 0);
    return int_from_i64(gettid());
}
Ref handle_ident(Obj self) { return state_get(self, BELLA_NAME("_a_ident")); }
Ref local_getattribute(Obj self, Args a) {       // local_getattro: the rest is the generic path's
    if (a.npos == 1 && a.nkw == 0 && as_str(a.pos(0)) != nullptr && name_arg(a.pos(0))->text == "__dict__") return instance_dict_of(self);
    return object_getattribute(self, a);
}
void fill_thread(Module* m) {
    fill_in_python(m, "_thread", "_thread", prelude_thread::module_body,
                   {{"_number_index", i_number_index}, {"_sequence_check", i_sequence_check}, {"_tp_name", i_tp_name}, {"_thread_ident", i_thread_ident},
                    {"_native_thread_id", i_native_thread_id}, {"_signals", i_signals}, {"_bella_refuse", i_bella_refuse}});
    auto* local = static_cast<ClassObject*>(dict_get(m->dict, Obj::of(BELLA_NAME("_local"))).object());
    Ref dict_getset = Ref::steal(local->attrs.pop(BELLA_NAME("__dict__")));   // local_getattro answers for __dict__: the type has no getset
    local->dict_without_getset = true;
    auto* getattribute = new Builtin("__getattribute__", local_getattribute, Obj{}, Binding::Method);
    getattribute->owner = local;
    getattribute->flags |= IMMORTAL;
    local->attrs.set(BELLA_NAME("__getattribute__"), Obj::of(getattribute));
    present_methods(local);
    auto* handle = static_cast<ClassObject*>(dict_get(m->dict, Obj::of(BELLA_NAME("_ThreadHandle"))).object());
    handle->attrs.set(BELLA_NAME("ident"), Obj::of(new GetSet("ident", handle, handle_ident, nullptr)));
}
// Py_ReprEnter and Py_ReprLeave: one list, with the containers' own (repr.cpp); _repr_enter is false when the object is in it
Ref i_repr_enter(Obj, Args a) {
    positional_only(a, "_repr_enter", 1, 1);
    return Ref::steal(boolean(repr_enter(a.pos(0)) == 0));
}
Ref i_repr_leave(Obj, Args a) {
    positional_only(a, "_repr_leave", 1, 1);
    repr_leave(a.pos(0));
    return none_ref();
}
// _count_elements' fast path: each key hashed once, whatever its __hash__ does
Ref i_count_element(Obj, Args a) {
    positional_only(a, "_count_element", 2, 2);
    Obj key = a.pos(1);
    std::int64_t h = hash_of(key);
    auto* d = static_cast<Dict*>(a.pos(0).object());
    Obj old = dict_find(d, key, h);
    Ref one = int_from_i64(1);
    if (old.is_unset()) {
        dict_set_hashed(d, key, h, one.get());
    } else {
        Ref held = Ref::share(old);
        Ref sum = binary(BinOp::Add, held.get(), one.get());
        dict_set_hashed(d, key, h, sum.get());
    }
    return none_ref();
}
Ref deque_maxlen(Obj self) {                     // deque_get_maxlen
    Ref bound = state_get(self, BELLA_NAME("_c_maxlen"));
    return bound.get().is_small() && bound.get().small_value() < 0 ? none_ref() : bound;
}
Ref factory_get(Obj self) {                      // a T_OBJECT member: None when there is none
    Ref value = optional_state(self, BELLA_NAME("_a_factory"));
    return value.get().is_unset() ? none_ref() : value;
}
void factory_set(Obj self, Obj value) {
    if (!value.is_unset()) {
        state_set(self, BELLA_NAME("_a_factory"), value);
    } else if (!optional_state(self, BELLA_NAME("_a_factory")).get().is_unset()) {
        state_del(self, BELLA_NAME("_a_factory"));
    }
}
Ref getter_doc(Obj self) { return state_get(self, BELLA_NAME("_b_doc")); }
void getter_doc_set(Obj self, Obj value) {
    state_set(self, BELLA_NAME("_b_doc"), value.is_unset() ? None() : value);
}
Ref i_hash_of(Obj, Args a);                       // _functools's, below: a hash taken once, then the dict's own operations with it
Ref i_get_hashed(Obj, Args a);
Ref i_set_hashed(Obj, Args a);
Ref i_pop_hashed(Obj, Args a);
// OrderedDict's primitives (runtime/prelude/_collections.py, Objects/odictobject.c): the dict's own probe with a hash already
// taken, so that a key's __eq__ runs as often as the C's lookups run it; what tells the C that its table was rebuilt; a view of
// it; and the C types of its views, subtypes of the dict's (which a class may not subclass)
Ref i_dict_index(Obj, Args a) {                  // (dict, key, hash): _odict_get_index_raw
    positional_only(a, "_dict_index", 3, 3);
    auto* d = static_cast<Dict*>(a.pos(0).object());
    std::int64_t h = 0;
    int_fits_i64(a.pos(2), h);
    auto absent = static_cast<std::int64_t>(d->entries.size());   // dk_nentries: where a new entry would go
    if (d->indices.empty()) return int_from_i64(absent);
    auto [slot, ix] = detail::probe(d, a.pos(1), h);
    return int_from_i64(ix >= 0 ? ix : absent);
}
Ref i_dict_shape(Obj, Args a) {                  // (dict): what od_resize_sentinel and od_fast_nodes_size measure, the table's layout and size
    positional_only(a, "_dict_shape", 1, 1);
    auto* d = static_cast<Dict*>(a.pos(0).object());
    Ref layout = int_from_i64(static_cast<std::int64_t>(d->layout));
    Ref size = int_from_i64(d->indices.empty() ? 1 : static_cast<std::int64_t>(d->indices.size()));   // Py_EMPTY_KEYS has one slot
    return tuple_new({layout.get(), size.get()});
}
Ref i_odict_view(Obj, Args a) {                  // (od, view type, which): _PyDictView_New(od, &PyODict*_Type)
    positional_only(a, "_odict_view", 3, 3);
    std::int64_t which = 0;
    int_fits_i64(a.pos(2), which);
    auto* v = new DictView(a.pos(0), static_cast<DictView::Which>(which));
    v->cls = static_cast<ClassObject*>(a.pos(1).object());   // one of the three, _collections' own
    return own(v);
}
Ref i_view_dict(Obj, Args a) {                   // (view): dv_dict
    positional_only(a, "_view_dict", 1, 1);
    return Ref::share(static_cast<DictView*>(a.pos(0).object())->dict);
}
Ref i_view_subtype(Obj, Args a) {                // (name, base, namespace): a C type over a dict view's, its methods the namespace's
    positional_only(a, "_view_subtype", 3, 3);
    ClassObject* c = builtin_type(name_arg(a.pos(0))->text.c_str(), {static_cast<ClassObject*>(a.pos(1).object())});
    for (auto& e : static_cast<Dict*>(a.pos(2).object())->entries)
        if (!e.key.is_unset()) c->set_attr(intern(name_arg(e.key)->text), e.value);
    return Ref::share(Obj::of(c));
}
void fill_collections(Module* m) {               // its types are named for `collections`, the module that shows them
    fill_in_python(m, "_collections", "collections", prelude_collections::module_body,
                   {{"_save_next", i_save_next}, {"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_bella_refuse", i_bella_refuse}, {"_count_element", i_count_element}, {"_eval_builtin", i_eval_builtin},
                    {"_repr_enter", i_repr_enter}, {"_repr_leave", i_repr_leave}, {"_hash_of", i_hash_of}, {"_get_hashed", i_get_hashed},
                    {"_set_hashed", i_set_hashed}, {"_pop_hashed", i_pop_hashed}, {"_dict_index", i_dict_index}, {"_dict_shape", i_dict_shape},
                    {"_odict_view", i_odict_view}, {"_view_subtype", i_view_subtype}, {"_view_dict", i_view_dict},
                    {"_held_once", i_held_once}, {"_tuple_set", i_tuple_set}});
    auto cls = [&](const char* n) { return static_cast<ClassObject*>(dict_get(m->dict, Obj::of(N(n))).object()); };
    cls("deque")->sequence_slots = true;
    for (const char* name : {"__len__", "append", "popleft"})
        static_cast<Builtin*>(cls("deque")->attrs.find(N(name))->object())->owner = cls("deque");
    auto member = [](ClassObject* c, const char* name, Ref (*get)(Obj), void (*set)(Obj, Obj)) {
        auto* g = new GetSet(name, c, get, set);
        g->cls = types().member_descriptor;
        g->deletable = true;
        c->attrs.set(N(name), Obj::of(g));
    };
    cls("deque")->attrs.set(BELLA_NAME("maxlen"), Obj::of(new GetSet("maxlen", cls("deque"), deque_maxlen, nullptr)));
    member(cls("defaultdict"), "default_factory", factory_get, factory_set);
    member(cls("_tuplegetter"), "__doc__", getter_doc, getter_doc_set);
}
// _functools's primitives
Ref i_has_dict(Obj, Args a) {                    // the C's self->dict is not NULL: an attribute set, or __dict__ asked for
    positional_only(a, "_has_dict", 1, 1);
    bool has = false;
    with_attribute_storage(a.pos(0), [&](auto* inst) { has = inst->dict != nullptr || inst->exposed() || !order_empty(inst); });
    return Ref::steal(boolean(has));
}
Ref i_own_dict(Obj, Args a) {                    // the C's self->dict, read or replaced: the field, whatever a class has under __dict__
    positional_only(a, "_own_dict", 1, 2);
    if (a.npos == 1) return instance_dict_of(a.pos(0));
    instance_dict_set(a.pos(0), a.pos(1));
    return none_ref();
}
Ref i_drop_dict(Obj, Args a) {                   // the C's Py_CLEAR(self->dict), which no descriptor of the type allows
    positional_only(a, "_drop_dict", 1, 1);
    drop_instance_dict(a.pos(0));
    return none_ref();
}
Ref i_method_new(Obj, Args a) {                  // PyMethod_New
    positional_only(a, "_method_new", 2, 2);
    return own(new Method(a.pos(0), a.pos(1)));
}
Ref i_hash_of(Obj, Args a) {
    positional_only(a, "_hash_of", 1, 1);
    return int_from_i64(hash_of(a.pos(0)));
}
// weakref_hash of a class's basic reference, the one _abc's look-ups hash too: the class's kept hash, read or filled
// (ClassObject::reference_hash, RL-938); one that raises is not kept (review F48, RL-1047). None for an object that is no
// class by its own type (PyType_Check), whatever its __class__ says: its reference hashes it as any other's
Ref i_class_reference_hash(Obj, Args a) {
    positional_only(a, "_class_reference_hash", 1, 1);
    if (!is_kind(a.pos(0), Kind::Class)) return none_ref();
    auto* cls = static_cast<ClassObject*>(a.pos(0).object());
    if (cls->reference_hash == -1) cls->reference_hash = hash_of(a.pos(0));
    return int_from_i64(cls->reference_hash);
}
Ref i_get_hashed(Obj, Args a) {                  // (dict, key, hash, default)
    positional_only(a, "_get_hashed", 4, 4);
    std::int64_t h = 0;
    int_fits_i64(a.pos(2), h);
    Obj found = dict_find(static_cast<Dict*>(a.pos(0).object()), a.pos(1), h);
    return Ref::share(found.is_unset() ? a.pos(3) : found);
}
Ref i_set_hashed(Obj, Args a) {                  // (dict, key, hash, value)
    positional_only(a, "_set_hashed", 4, 4);
    std::int64_t h = 0;
    int_fits_i64(a.pos(2), h);
    dict_set_hashed(static_cast<Dict*>(a.pos(0).object()), a.pos(1), h, a.pos(3));
    return none_ref();
}
Ref i_pop_hashed(Obj, Args a) {                  // (dict, key, hash, default)
    positional_only(a, "_pop_hashed", 4, 4);
    std::int64_t h = 0;
    int_fits_i64(a.pos(2), h);
    auto* d = static_cast<Dict*>(a.pos(0).object());
    Obj found = d->used == 0 ? Obj{} : dict_pop(d, a.pos(1), h);   // _PyDict_Pop_KnownHash
    if (found.is_unset()) return Ref::share(a.pos(3));
    return Ref::steal(found);
}
Ref i_is_callable(Obj, Args a) {                 // PyCallable_Check
    positional_only(a, "_is_callable", 1, 1);
    Obj v = a.pos(0);
    Kind k = v.is_object() ? v.object()->kind : Kind::Bool;
    if (k == Kind::PyFunction || k == Kind::Builtin || k == Kind::Method || k == Kind::Class || k == Kind::Function) return Ref::steal(boolean(true));
    return Ref::steal(boolean(!type_lookup(type_of(v), BELLA_NAME("__call__")).is_unset()));
}
Ref key_obj_get(Obj self) {                      // keyobject's member: unset reads as None, and del unsets it
    Ref v = optional_state(self, BELLA_NAME("_k_obj"));
    return v.get().is_unset() ? none_ref() : v;
}
void key_obj_set(Obj self, Obj value) {
    if (!value.is_unset()) state_set(self, BELLA_NAME("_k_obj"), value);
    else if (!optional_state(self, BELLA_NAME("_k_obj")).get().is_unset()) state_del(self, BELLA_NAME("_k_obj"));
}
void fill_functools(Module* m) {
    fill_in_python(m, "_functools", "functools", prelude_functools::module_body,
                   {{"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_repr_enter", i_repr_enter}, {"_repr_leave", i_repr_leave},
                    {"_bella_new_instance", i_bella_new_instance}, {"_has_dict", i_has_dict}, {"_drop_dict", i_drop_dict}, {"_method_new", i_method_new}, {"_hash_of", i_hash_of},
                    {"_get_hashed", i_get_hashed}, {"_set_hashed", i_set_hashed}, {"_pop_hashed", i_pop_hashed}, {"_is_callable", i_is_callable}});
    auto* key = static_cast<ClassObject*>(dict_get(m->dict, Obj::of(BELLA_NAME("KeyWrapper"))).object());
    key->disallow_instantiation = true;
    dict_del(m->dict, Obj::of(BELLA_NAME("KeyWrapper")));   // it is no name of the module's
    auto* g = new GetSet("obj", key, key_obj_get, key_obj_set);
    g->cls = types().member_descriptor;
    g->deletable = true;
    key->attrs.set(BELLA_NAME("obj"), Obj::of(g));
}
// Python/import.c, PyImport_ImportModuleAttr. The typing helpers spell out
// the same lookup but hold the module through the subsequent call or subscript.
static Ref i_import_module_attr(Obj, Args a) {
    positional_only(a, "_import_module_attr", 2, 3);
    Ref module = native_import(name_arg(a.pos(0))->text.c_str());
    Ref value = getattr(module.get(), intern(name_arg(a.pos(1))->text));
    if (a.npos == 3 && a.pos(2) == boolean(true)) return tuple_new({module.get(), value.get()});
    return value;
}
void fill_sre(Module* m) {
    fill_in_python(m, "_sre", "_sre", prelude_sre::module_body,
                   {{"_import_module_attr", i_import_module_attr},
                    {"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_keyword_suggestion", i_keyword_suggestion}, {"_sre_call", i_sre_call}, {"_present", i_present_c_class}});
}
void fill_codecs(Module* m) {
    fill_in_python(m, "_codecs", "_codecs", prelude_codecs::module_body,
                   {{"_tp_name", i_tp_name}, {"_keyword_suggestion", i_keyword_suggestion}, {"_codecs_call", i_codecs_call}});
}
IoHooks& io_hooks() {
    static IoHooks hooks;
    return hooks;
}
// A prelude hands over its pending exception in a one-item list. Pop it here so neither
// the prelude's locals nor the arguments of this call keep it through a failed hook's report.
Ref i_unraisable(Obj, Args a) {
    positional_only(a, "_unraisable", 2, 2);
    Ref exc = invoke(getattr(a.pos(1), BELLA_NAME("pop")).get(), {});
    if (a.pos(0) == None()) report_unraisable(std::move(exc));
    else report_unraisable(name_arg(a.pos(0))->text, std::move(exc));
    return none_ref();
}
Ref i_io_call(Obj, Args a) {                      // _io_call(name, ...)
    const std::string& name = name_arg(a.pos(0))->text;
    Args r{a.data + 1, a.npos - 1, nullptr, 0};
    if (name == "refuse") throw NotImplemented(name_arg(r.pos(0))->text);
    if (name == "unraisable") return i_unraisable(Obj{}, r);   // (message or None, [exception])
    if (name == "resource_warning") return i_resource_warning(Obj{}, r);   // (message, source)
    if (name == "warn") return i_bella_import_warning(Obj{}, r);   // (message, the category's name): PyErr_WarnEx(category, message, 1)
    if (name == "leak") {                        // what the C stores over without letting go of it: its count is never given
        incref(r.pos(0));                        // back, so it is not finalised (bufferedrwpair's __init__ again, RL-791)
        return none_ref();
    }
    if (name == "errno") {                       // the C's errno, set (one argument) or read: _bufferedwriter_raw_write's "errno = 0"
        if (r.npos == 1) {                       // before the raw stream's write and its "errnum = errno" after it (RL-751)
            errno = static_cast<int>(r.pos(0).small_value());
            return none_ref();
        }
        return int_from_i64(errno);
    }
    if (name == "lookup_text") {                 // _PyCodec_LookupTextEncoding(encoding, NULL)
        ensure_codecs();
        return invoke(codec_hooks().lookup_text.get(), {r.pos(0), None()});
    }
    if (name == "bases") return i_io_bases(r);   // (UnsupportedOperation): _IOBase, _RawIOBase, _BufferedIOBase, _TextIOBase (D15)
    if (name == "no_finalizer_at_death") return i_io_no_finalizer_at_death(r);
    if (name == "fileio") return i_io_fileio(r);   // _io.FileIO (D15)
    if (name == "buffered") return i_io_buffered(r);   // the four buffered types (D15)
    if (name == "stringio") return i_io_stringio(r);   // _io.StringIO (D15)
    if (name == "textio") return i_io_textio(r);   // _io.TextIOWrapper, _io.IncrementalNewlineDecoder (D15)
    if (name == "hooks") {                       // (open, std_stream)
        io_hooks().open = Ref::share(r.pos(0));
        io_hooks().std_stream = Ref::share(r.pos(1));
        return none_ref();
    }
    throw NotImplemented("_io primitive " + name);
}
void fill_io(Module* m) {
    fill_in_python(m, "_io", "_io", prelude_io::module_body,
                   {{"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_keyword_suggestion", i_keyword_suggestion}, {"_sys", i_posix_sys}, {"_io_call", i_io_call}, {"_has_dict", i_has_dict}, {"_own_dict", i_own_dict},
                    {"_warn", i_bella_import_warning}, {"_gc", i_gc}});
    dict_set(m->dict, Obj::of(BELLA_NAME("BlockingIOError")), Obj::of(exception_class("BlockingIOError")));
}
void fill_pwd(Module* m) {
    fill_in_python(m, "pwd", "pwd", prelude_pwd::module_body, {{"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_structseq", i_structseq}, {"_sys", i_posix_sys}});
}
void fill_grp(Module* m) {
    fill_in_python(m, "grp", "grp", prelude_grp::module_body,
                   {{"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_structseq", i_structseq}, {"_sys", i_posix_sys}});
}
void fill_locale(Module* m) {
    fill_in_python(m, "_locale", "_locale", prelude_locale::module_body, {{"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_sys", i_posix_sys}});
}
void fill_zlib(Module* m) {
    fill_in_python(m, "zlib", "zlib", prelude_zlib::module_body,
                   {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_number_index", i_number_index}, {"_zlib", i_zlib},
                    {"_warn", i_bella_import_warning}});
}
void fill_ast(Module* m) {
    fill_in_python(m, "_ast", "ast", prelude_ast::module_body, {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_warn", i_bella_import_warning},
                                                                {"_sequence_size", i_sequence_size}});
}
Ref i_bella_bootstrap(Obj, Args a) {             // a call of _frozen_importlib's function by name: what the prelude shares with bootstrap.py
    if (a.npos < 1 || a.nkw != 0) raise_new("TypeError", "_bella_bootstrap() takes a name and positional arguments");
    Obj fn = dict_get(bootstrap_module()->dict, Obj::of(intern(name_arg(a.pos(0))->text)));
    if (fn.is_unset()) raise_new("SystemError", "no " + name_arg(a.pos(0))->text + " in _frozen_importlib");
    std::vector<Obj> rest;
    for (std::size_t i = 1; i < a.npos; ++i) rest.push_back(a.pos(i));
    return invoke(fn, Args{rest.data(), rest.size(), nullptr, 0});
}
Ref i_bella_class_set(Obj, Args a) {             // a store into a type's dict as C makes one: a member a class statement cannot declare (__qualname__)
    positional_only(a, "_bella_class_set", 3, 3);
    if (!is_kind(a.pos(0), Kind::Class)) raise_new("TypeError", "_bella_class_set() needs a class");
    static_cast<ClassObject*>(a.pos(0).object())->set_attr(intern(name_arg(a.pos(1))->text), a.pos(2));
    return none_ref();
}
[[noreturn]] void raise_exception_object(Obj cls, Obj value);  // generator.cpp: _PyErr_SetObject
static Ref i_raise_exception_object(Obj, Args a) {
    positional_only(a, "_raise_exception_object", 2, 2);
    raise_exception_object(a.pos(0), a.pos(1));
}
void fill_json(Module* m) {
    fill_in_python(m, "_json", "_json", prelude_json::module_body,
                   {{"_import_module_attr", i_import_module_attr},
                    {"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_json_escape", i_json_escape},
                    {"_json_scanstring", i_json_scanstring}, {"_json_scan", i_json_scan}, {"_json_encode", i_json_encode},
                    {"_raise_exception_object", i_raise_exception_object}});
}
void fill_binascii(Module* m) {
    fill_in_python(m, "binascii", "binascii", prelude_binascii::module_body,
                   {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_keyword_suggestion", i_keyword_suggestion}, {"_warn", i_bella_import_warning}});
}
void fill_struct(Module* m) {
    fill_in_python(m, "_struct", "_struct", prelude_struct::module_body,
                   {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_keyword_suggestion", i_keyword_suggestion},
                    {"_float_pack", i_float_pack}, {"_float_unpack", i_float_unpack}, {"_as_c_complex", i_as_c_complex},
                    {"_warn", i_bella_import_warning}});
}
// time.cpp
Ref time_time(Obj, Args), time_time_ns(Obj, Args);
Ref time_monotonic(Obj, Args), time_monotonic_ns(Obj, Args);
Ref time_perf_counter(Obj, Args), time_perf_counter_ns(Obj, Args);
Ref time_process_time(Obj, Args), time_process_time_ns(Obj, Args);
Ref time_thread_time(Obj, Args), time_thread_time_ns(Obj, Args);
void fill_time(Module* m) {
    fill_in_python(m, "time", "time", prelude_time::module_body,
                   {{"_import_module_attr", i_import_module_attr},
                    {"time", time_time}, {"time_ns", time_time_ns},
                    {"monotonic", time_monotonic}, {"monotonic_ns", time_monotonic_ns},
                    {"perf_counter", time_perf_counter}, {"perf_counter_ns", time_perf_counter_ns},
                    {"process_time", time_process_time}, {"process_time_ns", time_process_time_ns},
                    {"thread_time", time_thread_time}, {"thread_time_ns", time_thread_time_ns},
                    {"_bella_refuse", i_bella_refuse}, {"_bella_bootstrap", i_bella_bootstrap}, {"_tp_name", i_tp_name}, {"_structseq", i_structseq},
                    {"_sys", i_posix_sys}, {"_warn", i_bella_import_warning}});
}
void fill_math_integer(Module* m) {
    // The built-in module `_math_integer`, whose own name is `math.integer` (its PyModuleDef's): the import system makes it
    // by the first and the module says the second
    Ref own_name = str_new("math.integer");
    m->name = Ref::share(own_name.get());
    dict_set(m->dict, Obj::of(BELLA_NAME("__name__")), own_name.get());
    fill_in_python(m, "math.integer", "math.integer", prelude_math_integer::module_body, {{"_tp_name", i_tp_name}});
}
Ref math_ulp(Obj, Args);   // libm.cpp
void fill_math(Module* m) {                      // math_exec: the module, then math.integer's six functions and the submodule itself
    fill_in_python(m, "math", "math", prelude_math::module_body,
                   {{"_tp_name", i_tp_name}, {"_libm", i_libm}, {"_float_pack", i_float_pack}, {"_float_unpack", i_float_unpack},
                    {"ulp", math_ulp},
                    {"_keyword_suggestion", i_keyword_suggestion}});
    // math_exec: PyImport_ImportModule("_math_integer"), the built-in module's own name, so sys.modules has it under that
    // name too; its six functions; and the module as math.integer, in sys.modules and in math
    Ref imported = import_module_level(Obj::of(BELLA_NAME("_math_integer")), Obj{}, Obj{}, Obj{}, 0);
    Obj integer = imported.get();
    Ref key = str_new("math.integer");
    dict_set(sys_modules(), key.get(), integer);   // _PyImport_SetModuleString("math.integer", intmath)
    for (const char* name : {"comb", "factorial", "gcd", "isqrt", "lcm", "perm"}) dict_set(m->dict, Obj::of(N(name)), getattr(integer, N(name)).get());
    dict_set(m->dict, Obj::of(BELLA_NAME("integer")), integer);
}
void fill_cmath(Module* m) {
    fill_in_python(m, "cmath", "cmath", prelude_cmath::module_body,
                   {{"_libm", i_libm}, {"_as_c_complex", i_as_c_complex}, {"_bella_refuse", i_bella_refuse}});
}
void fill_unicodedata(Module* m) {
    fill_in_python(m, "unicodedata", "unicodedata", prelude_unicodedata::module_body, {{"_tp_name", i_tp_name}, {"_bella_refuse", i_bella_refuse}},
                   unicodedata_primitives());
}
namespace {
void fill_digest(Module* m, const char* name, Ref (*body)(Module*)) {   // the digest modules share their primitives (hashes.cpp)
    fill_in_python(m, name, name, body,
                   {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_keyword_suggestion", i_keyword_suggestion},
                    {"_hash_new", i_hash_new}, {"_hash_update", i_hash_update}, {"_hash_digest", i_hash_digest}, {"_hash_xof", i_hash_xof}});
}
}  // namespace
void fill_md5(Module* m) { fill_digest(m, "_md5", prelude_md5::module_body); }
void fill_sha1(Module* m) { fill_digest(m, "_sha1", prelude_sha1::module_body); }
void fill_sha2(Module* m) { fill_digest(m, "_sha2", prelude_sha2::module_body); }
void fill_sha3(Module* m) { fill_digest(m, "_sha3", prelude_sha3::module_body); }
void fill_blake2(Module* m) { fill_digest(m, "_blake2", prelude_blake2::module_body); }
void fill_hmac(Module* m) { fill_digest(m, "_hmac", prelude_hmac::module_body); }
void fill_csv(Module* m) { fill_in_python(m, "_csv", "_csv", prelude_csv::module_body, {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}}); }
void fill_bisect(Module* m) {
    fill_in_python(m, "_bisect", "_bisect", prelude_bisect::module_body,
                   {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_number_index", i_number_index}});
}
void fill_random(Module* m) {
    fill_in_python(m, "_random", "_random", prelude_random::module_body,
                   {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_number_index", i_number_index}, {"_sys", i_posix_sys}});
}
void fill_statistics(Module* m) {
    fill_in_python(m, "_statistics", "_statistics", prelude_statistics::module_body,
                   {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_number_index", i_number_index}, {"_libm", i_libm}});
}
void fill_heapq(Module* m) { fill_in_python(m, "_heapq", "_heapq", prelude_heapq::module_body, {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}}); }
void fill_opcode(Module* m) {
    fill_in_python(m, "_opcode", "_opcode", prelude_opcode::module_body, {{"_bella_refuse", i_bella_refuse}, {"_number_index", i_number_index}});
}
Ref i_fd_seek(Obj, Args a) {                     // lseek(fd, offset, SEEK_SET) worked
    positional_only(a, "_fd_seek", 2, 2);
    std::int64_t fd = 0, offset = 0;
    int_fits_i64(a.pos(0), fd);
    int_fits_i64(a.pos(1), offset);
    return Ref::steal(boolean(::lseek(static_cast<int>(fd), static_cast<off_t>(offset), SEEK_SET) != static_cast<off_t>(-1)));
}
namespace {
struct WarningHooks { Ref warn, warn_explicit; };
WarningHooks& warning_hooks() {
    static WarningHooks hooks;
    return hooks;
}
}  // namespace
Obj warning_function(bool explicitly) {
    Ref& kept = explicitly ? warning_hooks().warn_explicit : warning_hooks().warn;
    if (kept.get().is_unset()) import_module_level(Obj::of(BELLA_NAME("_warnings")), None(), None(), None(), 0);   // fill_warnings keeps them
    return kept.get();
}
void fill_warnings(Module* m) {
    fill_in_python(m, "_warnings", "_warnings", prelude_warnings::module_body,
                   {{"_import_module_attr", i_import_module_attr},
                    {"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_number_index", i_number_index}, {"_frame", i_warnings_frame}, {"_quiet_callers", i_warnings_quiet_callers},
                    {"_bella_finalizing", [](Obj, Args) { return Ref::steal(boolean(interpreter_finalizing())); }},
                    {"_bella_import_if_held", i_bella_import_if_held}, {"_raise_exception_object", i_raise_exception_object},
                    {"_find_source_encoding", i_find_source_encoding}, {"_fd_seek", i_fd_seek}, {"_bella_holds", i_bella_holds}});
    warning_hooks().warn = Ref::share(dict_get(m->dict, Obj::of(BELLA_NAME("warn"))));
    warning_hooks().warn_explicit = Ref::share(dict_get(m->dict, Obj::of(BELLA_NAME("warn_explicit"))));
}
void fill_suggestions(Module* m) { fill_in_python(m, "_suggestions", "_suggestions", prelude_suggestions::module_body, {{"_tp_name", i_tp_name}}); }
void fill_tokenize(Module* m) {
    fill_in_python(m, "_tokenize", "_tokenize", prelude_tokenize::module_body, {{"_tp_name", i_tp_name}, {"_tokenizer", i_tokenizer}});
}
void fill_atexit(Module* m) { fill_in_python(m, "atexit", "atexit", prelude_atexit::module_body, {{"_unraisable", i_unraisable}}); }
void fill_gc(Module* m) {
    fill_in_python(m, "gc", "gc", prelude_gc::module_body, {{"_gc", i_gc}, {"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}});
}
void fill_signal(Module* m) {                    // its two types are named for `signal`, as CPython's are (signal.struct_siginfo, signal.ItimerError)
    fill_in_python(m, "_signal", "signal", prelude_signal::module_body,
                   {{"_tp_name", i_tp_name}, {"_structseq", i_structseq}, {"_warn", i_bella_import_warning}, {"_signals", i_signals}});
}
// _imp.exec_builtin. Only a module created here can have a pending execution.
// _load_unlocked owns sys.modules and spec._initializing on both exits.
Ref exec_builtin(Obj, Args a) {
    Obj value = a.pos(0);
    if (is_kind(value, Kind::Module)) {
        auto* m = static_cast<Module*>(value.object());
        for (auto& [name, n] : native_registry()) {
            if (n.made != m || !n.exec || n.executing_or_done) continue;
            n.executing_or_done = true;          // including a recursive exec_builtin
            try {
                n.exec(m);
            } catch (const PyError& e) {
                // A failed import did not deliver this module. A retry must
                // create fresh exports even if another module kept the old ones.
                note_native_module(name.c_str(), nullptr);
                n.made = nullptr;
                n.handed = n.executing_or_done = false;
                rethrow(e);
            }
            break;
        }
    }
    return Ref::steal(Obj::small(0));
}
void fill_imp(Module* m) {
    fill_in_python(m, "_imp", "_imp", prelude_imp::module_body,
                   {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_cpython_table", i_cpython_table}, {"_source_hash", i_source_hash},
                    {"_bella_create_builtin", i_bella_create_builtin}, {"_bella_exec_builtin", exec_builtin}, {"_bella_set_lazy_attributes", i_bella_set_lazy_attributes},
                    {"_bella_is_builtin", i_bella_is_builtin}});
}
void fill_decimal(Module* m) {                   // _decimal, the C module: libmpdec 4.0.0 under the prelude (RL-1137, the author's C)
    fill_in_python(m, "_decimal", "decimal", prelude_decimal::module_body,
                   {{"_import_module_attr", i_import_module_attr},
                    {"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_warn", i_bella_import_warning}, {"_mpd", i_mpd},
                    {"_context_var_type", i_context_var_type}});
    static const std::vector<std::pair<const Str*, const Str*>> context_getattr{{BELLA_NAME("traps"), BELLA_NAME("_traps_dict")},
                                                                                {BELLA_NAME("flags"), BELLA_NAME("_flags_dict")}};
    static_cast<ClassObject*>(dict_get(m->dict, Obj::of(BELLA_NAME("Context"))).object())->state_attributes = &context_getattr;
}
// Keep the runtime entry point independent of assignments to the public module attribute.
static Ref context_copy;
static ClassObject* context_class = nullptr;
bool is_context(Obj value) { return type_of(value) == context_class; }
void fill_contextvars(Module* m) {
    fill_in_python(m, "_contextvars", "_contextvars", prelude_contextvars::module_body, {{"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}});
    context_copy = Ref::share(dict_get(m->dict, Obj::of(BELLA_NAME("copy_context"))));
    context_class = static_cast<ClassObject*>(dict_get(m->dict, Obj::of(BELLA_NAME("Context"))).object());
}
Ref copy_current_context() {
    native_module_create("_contextvars");
    return invoke(context_copy.get(), {});
}
void fill_typing(Module* m) {
    fill_in_python(m, "_typing", "typing", prelude_typing::module_body,
                   {{"_import_module_attr", i_import_module_attr},
                    {"_bella_refuse", i_bella_refuse}, {"_tp_name", i_tp_name}, {"_bella_caller_module", i_bella_caller_module},
                    {"_bella_class_set", i_bella_class_set}, {"_bella_bootstrap", i_bella_bootstrap},
                    {"_sequence_size", i_sequence_size}, {"_sequence_concat", i_sequence_concat}, {"_tp_name", i_tp_name}});
}
// ScandirIterator_finalize: catch the warning here, where it is still the pending
// exception. A Python except suite would keep it and chain it to a hook failure (RL-1492).
Ref i_scandir_warning(Obj, Args a) {
    positional_only(a, "_resource_warning", 1, 1);
    Obj self = a.pos(0);
    try {
        Ref message = str_new("unclosed scandir iterator " + name_arg(repr_of(self).get())->text);
        Obj args[] = {message.get(), self};
        return i_resource_warning(Obj{}, Args{args, 2});
    } catch (PyError& e) {
        if (is_subclass(type_of(e.exc.get()), exception_class("Warning")))
            report_unraisable("Exception ignored while finalizing scandir iterator ", self, take_raised(e));
    }
    return none_ref();
}
void fill_posix(Module* m) {
    fill_in_python(m, "posix", "posix", prelude_posix::module_body,
                   {{"_number_index", i_number_index}, {"_tp_name", i_tp_name}, {"_keyword_suggestion", i_keyword_suggestion}, {"_structseq", i_structseq}, {"_sys", i_posix_sys}, {"_sequence_check", i_sequence_check},
                    {"_resource_warning", i_scandir_warning}, {"_warn", i_bella_import_warning}});
    dict_set(m->dict, Obj::of(BELLA_NAME("error")), Obj::of(exception_class("OSError")));
    static_cast<ClassObject*>(dict_get(m->dict, Obj::of(BELLA_NAME("DirEntry"))).object())->disallow_instantiation = true;
}
void fill_errno(Module* m) { fill_in_python(m, "errno", "", prelude_errno::module_body, {}); }
void fill_stat(Module* m) { fill_in_python(m, "_stat", "", prelude_stat::module_body, {{"_number_index", i_number_index}}); }
void fill_string(Module* m) {
    fill_in_python(m, "_string", "", prelude_string::module_body,
                   {{"_markup_next", i_markup_next}, {"_field_split", i_field_split}, {"_field_next", i_field_next}, {"_tp_name", i_tp_name}});
}
void fill_operator(Module* m) {                  // its types are named for `operator`, the module that shows them
    fill_in_python(m, "_operator", "operator", prelude_operator::module_body,
                   {{"_import_module_attr", i_import_module_attr},
                    {"_number_index", i_number_index}, {"_lookup_special", i_lookup_special}, {"_sequence_concat", i_sequence_concat}, {"_tp_name", i_tp_name}});
}

void set_bootstrap_module(Module* m) { bootstrap_module() = m; }
namespace {
Module*& external_module() {
    static Module* m = nullptr;
    return m;
}
}  // namespace
void set_external_module(Module* m) { external_module() = m; }
namespace {
Module*& stand_ins_module() {
    static Module* m = nullptr;
    return m;
}
}  // namespace
// bootstrap_c.py's module: bootstrap's namespace, through a module of the runtime's own that is not the import text's, so that
// it finds a builtin in the builtins as the program started with them (RL-1106); to the program it is bootstrap's
Module* stand_ins_over(Module* bootstrap) {
    auto* m = new Module("_frozen_importlib");
    Dict* own = std::exchange(m->dict, bootstrap->dict);
    incref(m->dict);
    own->flags &= ~GC_EXTERNAL;                 // discard the fresh empty dict, before the module is exposed
    decref(own);
    forget_module(m);                            // not a module of sys.modules; a namespace the runtime's own code runs in
    // The three start-up preludes for C types run outside fill_in_python.
    // Bind the primitive in their private globals, never in builtins itself.
    Ref lookup = bella::own(new Builtin("_import_module_attr", i_import_module_attr));
    auto* tmpl = static_cast<ClassObject*>(dict_get(intrinsics(), Obj::of(BELLA_NAME("template"))).object());
    auto* reduce = static_cast<Builtin*>(tmpl->attrs.find(BELLA_NAME("__reduce__"))->object());
    for (Module* ns : {m, as_function(view_of_memory_function().get())->module, as_function(reduce->written.get())->module})
        dict_set(ns->dict, Obj::of(BELLA_NAME("_import_module_attr")), lookup.get());
    stand_ins_module() = m;
    return m;
}
bool is_bootstrap_prelude(const Module* m) {
    return m != nullptr && (m == bootstrap_module() || m == external_module() || m == stand_ins_module());
}
bool runs_import_text(const Module* m) { return m != nullptr && (m == bootstrap_module() || m == external_module()); }
namespace {
const char* bootstrap_scope(const Module* m) { return m == external_module() ? "_frozen_importlib_external" : "_frozen_importlib"; }
std::unordered_set<std::string>& hidden_names(const Module* m) {
    static std::unordered_set<std::string> boot, ext;
    return m == external_module() ? ext : boot;
}
}  // namespace
std::string bootstrap_class_scope(const ClassObject* c) {
    if (!c->heap_type) return {};
    const Obj* said = c->attrs.find(BELLA_NAME("__module__"));
    const Str* text = said != nullptr ? as_str(*said) : nullptr;
    if (text == nullptr) return {};
    Module* m = text->text == "_frozen_importlib" ? bootstrap_module() : text->text == "_frozen_importlib_external" ? external_module() : nullptr;
    if (m == nullptr) return {};
    Obj held = dict_get(m->dict, Obj::of(intern(c->name)));   // the module's own class of that name, not a program's that says so
    return held.is_object() && held.object() == c ? text->text + "." + c->name : std::string{};
}
void hide_bootstrap_names() {
    for (Module* m : {bootstrap_module(), external_module()}) {
        if (m == nullptr) continue;
        note_filled(m);                          // a name of CPython's absent later is one the program deleted (RL-1068)
        if (m == bootstrap_module()) importlib_ready = true;
        for (auto& e : m->dict->entries)
            if (!e.key.is_unset())
                if (const Str* k = as_str(e.key); k != nullptr && !cpython_has(bootstrap_scope(m), k->text)) hidden_names(m).insert(k->text);
    }
}
bool bootstrap_hides(const Module* m, const Str* name) { return is_bootstrap_prelude(m) && hidden_names(m).contains(name->text); }
void refuse_bootstrap_assignment(const Module* m, const Str* name) {
    throw NotImplemented(std::string(bootstrap_scope(m)) + "." + name->text + " assigned by the program (the runtime keeps an object of its own under that "
                         "name in the module)");
}
void refuse_bootstrap_namespace(const Module* m) {
    throw NotImplemented(std::string("the namespace of ") + bootstrap_scope(m) + " as a whole (dir, vars, __dict__ or a function's __globals__: the runtime keeps names of its own "
                         "in it, which CPython's module does not have)");
}
// An import by a name whose class overrides a method of str stops the program (E-04; the author's decision of 2026-11-26,
// Question 52). CPython's import system is Python and calls the methods of the name it is handed (the lock table's
// `__hash__` and `__eq__`, the path finder's `__add__` and `rpartition`), which a closed world of one thread does not do
// alike; an exact str, and a subclass that overrides none of str's methods, have nothing a program sees. Two are left
// out: `__new__` makes the object and no later call reaches it, and `__repr__` the import system's text calls where
// CPython's does, for the message of a module not found (every StrEnum member has Enum's). `importlib.import_module`
// makes an exact str of the name first
void refuse_hooked_name(Obj name) {
    if (as_str(name) == nullptr || is_exact_str(name)) return;
    ClassObject* cls = type_of(name);
    for (auto& [k, v] : types().str->attrs.items()) {
        if (k->text == "__new__" || k->text == "__repr__" || k->text == "__doc__") continue;
        if (type_lookup(cls, k) != v)
            throw NotImplemented("an import by a name whose class overrides str's " + k->text +
                                 " (CPython's import system calls the methods of the name it is handed: E-04)");
    }
}
Ref i_bella_plain_name(Obj, Args a) {            // the same for the import system's own text (_gcd_import)
    positional_only(a, "_bella_plain_name", 1, 1);
    refuse_hooked_name(a.pos(0));
    return none_ref();
}
Ref i_bella_is_builtin(Obj, Args a) {            // one of the runtime's built-in modules: sys and builtins, then the table
    positional_only(a, "_bella_is_builtin", 1, 2);
    if (as_str(a.pos(0)) == nullptr) {           // no str: not among sys.builtin_module_names, and with a function's name given
        if (a.npos == 2)                         // second that function's TypeError, as _imp.is_builtin's (RL-1033)
            raise_new("TypeError", name_arg(a.pos(1))->text + "() argument must be str, not " +
                                       bad_argument_type(a.pos(0)));
        return Ref::steal(boolean(false));
    }
    const std::string& name = name_arg(a.pos(0))->text;
    return Ref::steal(boolean(name == "sys" || name == "builtins" || native_registry().contains(name)));
}
// A built-in module the runtime has written, made once: for _imp.create_builtin, and for the runtime's own use of one that
// CPython has from its start and no program was handed yet (_weakref's type, abc.cpp)
Module* native_module_create(const char* name) {
    NativeModule& n = native_registry().at(name);
    if (n.made == nullptr) {
        n.made = new_module(name);
        // the names table has a module's names under the name the module gives itself, which for one built-in module is
        // not the name it is imported by (_math_integer is math.integer)
        const bool integer = std::string_view(name) == "_math_integer";
        note_native_module(integer ? "math.integer" : name, n.made);
        n.fill(n.made);
        adopt_functions(n.made);
        order_as_cpython(n.made, integer ? "math.integer" : std::string_view(name));
        note_filled(n.made);
    }
    return n.made;
}
// _imp.create_builtin. CPython's makes a module object at each call (create_builtin, Python/import.c), with its functions,
// and for a module of per-module state its classes, made again; for sys and builtins it gives the module sys.modules holds
// (import_add_module), which is the module itself until the program deleted or replaced the entry. A compiled program's
// built-in module is one object: a second is E-04's, and stops (Question 54, RL-1013). Handing a module out is what counts,
// not making it, since the runtime makes one for its own use (native_module_create)
Ref i_bella_create_builtin(Obj, Args a) {
    positional_only(a, "_bella_create_builtin", 1, 1);
    const std::string& name = name_arg(a.pos(0))->text;
    auto second = [&] {
        return NotImplemented("a second module object of the built-in module '" + name +
                              "' (a compiled program's built-in module is one object: import-system customisation, E-04)");
    };
    if (name == "sys" || name == "builtins") {
        Module* m = name == "sys" ? sys_module() : builtins_module();
        if (dict_get(sys_modules(), Obj::of(N(name.c_str()))) != Obj::of(m)) throw second();
        return Ref::share(Obj::of(m));
    }
    if (!native_registry().contains(name))       // one of sys.builtin_module_names the runtime has not written
        throw NotImplemented("the built-in module '" + name + "' (CPython has it; the runtime does not yet)");
    NativeModule& n = native_registry().at(name);
    if (n.handed) throw second();
    n.handed = true;
    return Ref::share(Obj::of(native_module_create(name.c_str())));
}
Ref i_bella_native_module(Obj, Args a) {         // the bootstrap's _imp, which CPython's C makes before any import: not handed out
    positional_only(a, "_bella_native_module", 1, 1);
    return Ref::share(Obj::of(native_module_create(name_arg(a.pos(0))->text.c_str())));
}

void warn_ex(const char* category, const std::string& message) { runtime_warning(category, message); }   // for the rest of the runtime
Ref i_bella_import_warning(Obj, Args a) {        // _warnings.warn(msg, ImportWarning), or of the category named second: see runtime_warning
    positional_only(a, "_bella_import_warning", 1, 2);
    runtime_warning(a.npos == 2 ? name_arg(a.pos(1))->text.c_str() : "ImportWarning", name_arg(a.pos(0))->text);
    return none_ref();
}
void runtime_warn(const char* category, const std::string& message) { runtime_warning(category, message); }
bool& shutting_down() {
    static bool down = false;
    return down;
}
Ref i_bella_shutting_down(Obj, Args) { return Ref::steal(boolean(shutting_down())); }
Ref i_bella_refuse(Obj, Args a) {                // a facility phase 1 lacks, where it would run
    positional_only(a, "_bella_refuse", 1, 1);
    throw NotImplemented(name_arg(a.pos(0))->text);
}

// remove_importlib_frames (Python/import.c): a traceback that leaves an import loses the import system's entries (their
// frames are CPython's: Question 43, C-8-22), all of them for an ImportError and otherwise each stretch of them that ends in
// _call_with_frames_removed; CPython keeps them under -v, which a compiled program never has (D-18). Link for link as
// CPython's: an entry let go of here keeps nothing alive that its frame object does not
static void remove_importlib_frames(Obj exc) {
    if (!is_exception_instance(exc)) return;
    const bool always_trim = isinstance(exc, exception_class("ImportError"));
    Obj first = traceback_of(exc);
    Ref base = first.is_unset() || first == None() ? Ref{} : Ref::share(first);
    Ref* prev_link = &base;
    Ref* outer_link = nullptr;
    bool in_importlib = false;
    Obj tb = base.get();
    while (!tb.is_unset() && is_kind(tb, Kind::Traceback)) {
        auto* t = static_cast<Traceback*>(tb.object());
        Obj next = t->next.get();
        const std::string_view file = t->code->filename;
        const bool now_in_importlib = file == "<frozen importlib._bootstrap>" || file == "<frozen importlib._bootstrap_external>";
        if (now_in_importlib && !in_importlib) outer_link = prev_link;   // the link to this stretch of the import system's entries
        in_importlib = now_in_importlib;
        if (in_importlib && (always_trim || std::string_view(t->code->name) == "_call_with_frames_removed")) {
            *outer_link = next.is_unset() ? Ref{} : Ref::share(next);   // Py_XSETREF(*outer_link, Py_XNewRef(next)): next first
            prev_link = outer_link;
        } else {
            prev_link = &t->next;
        }
        tb = next;
    }
    set_exception_field(exc, "__traceback__", base.get().is_unset() ? None() : base.get());
}

// ---- PyImport_ImportModuleLevelObject ----
// Only the invalid-value display can use the runtime's own printer on a miss.
// Make that decision at import's first lookup: even looking in sys.modules can run Python.
template<bool for_display>
[[gnu::always_inline]] static inline Ref load_absolute(const Ref& abs_name) {
    Ref mod = get_module(abs_name.get());
    if constexpr (for_display) {
        Obj name = abs_name.get();
        if (mod.get().is_unset() && i_bella_holds(Obj{}, Args{&name, 1}).get() == boolean(false)) return mod;
    }
    if (!mod.get().is_unset() && mod.get() != None()) {
        bool initializing = ensure_initialized(mod.get(), abs_name.get());
        if (get_module(abs_name.get()).get() == mod.get()) {
            if (!initializing && has_lazy_submodules()) clear_lazy_submodule(name_arg(abs_name.get())->text, true);
            return mod;
        }
        // The recheck temporary is gone. Drop the old module before the retry too.
    }
    mod = Ref{};
    mod = call_bootstrap("_find_and_load", {abs_name.get(), import_func()});
    return mod;
}

static Ref import_level(Obj name, Obj globals, Obj fromlist, std::int64_t level);
Ref import_module_level(Obj name, Obj globals, Obj locals, Obj fromlist, std::int64_t level) {
    (void)locals;
    try {
        return import_level(name, globals, fromlist, level);
    } catch (const PyError& e) {                 // the error exit: final_mod == NULL
        remove_importlib_frames(e.exc.get());
        rethrow(e);
    }
}
static Ref import_level(Obj name, Obj globals, Obj fromlist, std::int64_t level) {
    if (name.is_unset()) raise_new("ValueError", "Empty module name");
    if (as_str(name) == nullptr) raise_new("TypeError", "module name must be a string");
    if (level < 0) raise_new("ValueError", "level must be >= 0");
    refuse_hooked_name(name);
    Ref abs_name = absolute_name(name, globals, level);
    Ref mod = load_absolute<false>(abs_name);
    bool has_from = !fromlist.is_unset() && fromlist != None() && truth(fromlist);
    if (!has_from) {
        const std::string& n = name_arg(name)->text;
        if (level == 0 || !n.empty()) {
            std::size_t dot = n.find('.');
            if (dot == std::string::npos) return mod;
            if (level == 0) {
                Ref front = str_new(std::string_view(n).substr(0, dot));
                return import_module_level(front.get(), Obj{}, Obj{}, Obj{}, 0);
            }
            std::size_t cut_off = n.size() - dot;
            const std::string& abs = name_arg(abs_name.get())->text;
            Ref to_return = str_new(std::string_view(abs).substr(0, abs.size() - cut_off));
            Ref final_mod = get_module(to_return.get());
            if (final_mod.get().is_unset()) {
                Ref text = str_new(quoted(to_return.get()) + " not in sys.modules as expected");
                Ref exc = invoke(Obj::of(exception_class("KeyError")), {text.get()});
                raise(exc.get());
            }
            return final_mod;
        }
        return mod;
    }
    Ref path = optional_attr(mod.get(), BELLA_NAME("__path__"));
    if (!path.get().is_unset()) return call_bootstrap("_handle_fromlist", {mod.get(), fromlist, import_func()});
    return mod;
}

// Python/import.c, PyImport_ImportModule -> PyImport_Import. Call the
// current import function for its side effect, then take the qualified
// module from the interpreter's cache. Its parent need not have it yet.
template<bool for_display>
[[gnu::always_inline]] static inline Ref native_import_impl(const char* name) {
    Ref key = str_new(name);
    Ref fromlist = list_new({});
    auto* frame = detail::current_frame();
    Ref globals = frame ? Ref::share(Obj::of(frame->module->dict)) : dict_new();
    if (!frame)
        dict_set(static_cast<Dict*>(globals.get().object()), Obj::of(BELLA_NAME("__builtins__")), Obj::of(builtins_module()));
    // Bootstrap's builtins are live too, held outside its namespace.
    Ref builtins = frame && runs_import_text(frame->module) ? Ref::share(Obj::of(import_builtins_of(frame->module)))
                                                             : getitem(globals.get(), Obj::of(BELLA_NAME("__builtins__")));
    Ref importer = is_dict(builtins.get()) ? getitem(builtins.get(), Obj::of(BELLA_NAME("__import__")))
                                           : getattr(builtins.get(), BELLA_NAME("__import__"));
    bool unlinked = false;
    if (for_display && importer.get() == import_func()) {
        // The default importer, a top-level name and an empty fromlist. Drop its
        // result before looking up the module whose printer we will actually use.
        try {
            unlinked = load_absolute<true>(key).get().is_unset();
        } catch (const PyError& e) {
            remove_importlib_frames(e.exc.get());
            rethrow(e);
        }
    } else {
        invoke(importer.get(), {key.get(), globals.get(), globals.get(), fromlist.get(), Obj::small(0)});
    }
    Ref module = unlinked ? Ref{} : get_module(key.get());
    if (!unlinked && module.get().is_unset()) raise(invoke(Obj::of(exception_class("KeyError")), {key.get()}).get());
    return module;
}
Ref native_import(const char* name) { return native_import_impl<false>(name); }
[[gnu::cold]] Ref import_display_traceback() { return native_import_impl<true>("traceback"); }

// builtins.__import__(name, globals=None, locals=None, fromlist=(), level=0)
Ref b_import(Obj, Args a) {
    static const char* const params[] = {"name", "globals", "locals", "fromlist", "level"};
    Obj given[5] = {};
    if (a.npos > 5) raise_new("TypeError", "__import__() takes at most 5 arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    for (std::size_t i = 0; i < a.npos; ++i) given[i] = a.pos(i);
    for (std::size_t k = 0; k < a.nkw; ++k) {
        std::size_t j = 0;
        while (j < 5 && a.kwnames[k]->text != params[j]) ++j;
        if (j == 5) raise_new("TypeError", "__import__() got an unexpected keyword argument '" + a.kwnames[k]->text + "'");
        if (!given[j].is_unset())
            raise_new("TypeError", std::string("argument for __import__() given by name ('") + params[j] +
                                       "') and position (" + std::to_string(j + 1) + ")");
        given[j] = a.kw(k);
    }
    if (given[0].is_unset()) raise_new("TypeError", "__import__() missing required argument 'name' (pos 1)");
    std::int64_t level = given[4].is_unset() ? 0 : level_value(given[4]);
    return import_module_level(given[0], given[1], given[2], given[3], level);
}

// ---- IMPORT_NAME: _PyEval_LazyImportName, then _PyEval_ImportName ----
Ref import_name(Obj name, Obj fromlist, Obj level, Obj mode, Module* m, Obj ns) {
    Obj globals = Obj::of(m->dict);
    // the frame's builtins: a compiled module's are the builtins module's dict, a staged text's its own when given one (RL-1167)
    Dict* frame_builtins = import_builtins_of(m);
    Obj builtins = Obj::of(frame_builtins);
    std::string_view how = name_arg(mode)->text;
    bool lazy = how == "lazy";
    if (how == "default" && ns == globals) {
        // __lazy_modules__ at module level names the module (the lazy-imports mode is always "normal", D-18)
        Obj listed = dict_get(m->dict, Obj::of(BELLA_NAME("__lazy_modules__")));
        if (!listed.is_unset()) {
            Ref keep = Ref::share(listed);
            Ref abs = absolute_name(name, globals, level_value(level));
            Ref in = compare(CmpOp::In, abs.get(), keep.get());
            lazy = truth(in.get());
        }
    }
    Obj locals = ns.is_unset() ? None() : ns;
    if (lazy) {
        Ref f = Ref::share(dict_get(frame_builtins, Obj::of(BELLA_NAME("__lazy_import__"))));
        if (f.get().is_unset()) raise_new("ImportError", "__lazy_import__ not found");
        if (f.get() == lazy_import_func()) return lazy_import_module_level(name, builtins, globals, fromlist, level_value(level));
        return invoke(f.get(), {name, globals, locals, fromlist, level});
    }
    Ref f = Ref::share(dict_get(frame_builtins, Obj::of(BELLA_NAME("__import__"))));
    if (f.get().is_unset()) raise_new("ImportError", "__import__ not found");
    if (f.get() == import_func()) return import_module_level(name, globals, locals, fromlist, level_value(level));
    return invoke(f.get(), {name, globals, locals, fromlist, level});
}

// ---- IMPORT_FROM: _PyEval_ImportFrom ----
Ref import_from(Obj v, const Str* name) {
    if (is_kind(v, Kind::LazyImport)) return lazy_import_from(v, name);
    Ref x = optional_attr(v, name);
    if (!x.get().is_unset()) return x;
    // in case this failed because of a circular relative import, the module itself from sys.modules
    Ref mod_name = optional_attr(v, BELLA_NAME("__name__"));
    if (!mod_name.get().is_unset() && as_str(mod_name.get()) != nullptr) {
        Ref full = str_new(name_arg(mod_name.get())->text + "." + name->text);
        Ref found = get_initialized_module(full.get());
        if (!found.get().is_unset()) return found;
    } else {
        mod_name = Ref{};
    }
    Ref shown = mod_name.get().is_unset() ? str_new("<unknown module name>") : Ref::share(mod_name.get());
    Ref spec = optional_attr(v, BELLA_NAME("__spec__"));
    std::string msg;
    Ref origin;
    if (spec.get().is_unset()) {
        msg = "cannot import name " + quoted(Obj::of(name)) + " from " + quoted(shown.get()) + " (unknown location)";
    } else {
        origin = spec_file_origin(spec.get());
        bool shadowing = possibly_shadowing(origin.get());
        bool shadowing_stdlib = shadowing && is_stdlib_name(shown.get());
        if (origin.get().is_unset() && is_kind(v, Kind::Module)) {     // PyModule_GetFilenameObject
            Obj file = dict_get(static_cast<Module*>(v.object())->dict, Obj::of(BELLA_NAME("__file__")));
            if (!file.is_unset() && as_str(file) != nullptr) origin = Ref::share(file);
        }
        std::string n = quoted(Obj::of(name)), mn = quoted(shown.get());
        if (shadowing_stdlib) {
            msg = "cannot import name " + n + " from " + mn + " (consider renaming " + quoted(origin.get()) +
                  " since it has the same name as the standard library module named " + mn +
                  " and prevents importing that standard library module)";
        } else if (spec_is_initializing(spec.get())) {
            if (shadowing)
                msg = "cannot import name " + n + " from " + mn + " (consider renaming " + quoted(origin.get()) +
                      " if it has the same name as a library you intended to import)";
            else if (!origin.get().is_unset())
                msg = "cannot import name " + n + " from partially initialized module " + mn +
                      " (most likely due to a circular import) (" + name_arg(origin.get())->text + ")";
            else
                msg = "cannot import name " + n + " from partially initialized module " + mn +
                      " (most likely due to a circular import)";
        } else if (!origin.get().is_unset()) {
            msg = "cannot import name " + n + " from " + mn + " (" + name_arg(origin.get())->text + ")";
        } else {
            msg = "cannot import name " + n + " from " + mn + " (unknown location)";
        }
    }
    Ref exc = import_error("ImportError", msg, mod_name.get(), origin.get(), Obj::of(name));
    raise(exc.get());
}

// ---- import *: import_all_from ----
void import_star(Obj v, Obj locals) {
    Ref all = optional_attr(v, BELLA_NAME("__all__"));
    bool skip_leading_underscores = false;
    if (all.get().is_unset()) {
        Ref dict = optional_attr(v, BELLA_NAME("__dict__"));
        if (dict.get().is_unset()) raise_new("ImportError", "from-import-* object has no __dict__ and no __all__");
        Ref keys = getattr(dict.get(), BELLA_NAME("keys"));    // PyMapping_Keys
        Ref listed = invoke(keys.get(), {});
        all = invoke(Obj::of(types().list), {listed.get()});
        skip_leading_underscores = true;
    }
    for (std::int64_t pos = 0;; ++pos) {
        Ref name;
        Obj seq = all.get();                     // an attribute read or store can change __all__ in place
        if (is_exact_list(seq) || is_exact_tuple(seq)) {
            const auto& items = is_exact_list(seq) ? static_cast<List*>(seq.object())->items : static_cast<Tuple*>(seq.object())->items;
            if (static_cast<std::size_t>(pos) >= items.size()) break;
            name = Ref::share(items[static_cast<std::size_t>(pos)]);
        } else try {
            Ref index = Ref::steal(Obj::small(pos));
            // PySequence_GetItem: a sequence's item, nothing else's
            if (is_kind(seq, Kind::Dict)) raise_new("TypeError", "dict is not a sequence");
            if (as_str(seq) == nullptr && !is_kind(seq, Kind::List) && !is_kind(seq, Kind::Tuple) && !is_kind(seq, Kind::Range) &&
                (is_kind(seq, Kind::Set) || type_lookup(type_of(seq), BELLA_NAME("__getitem__")).is_unset()))
                raise_new("TypeError", "'" + name_cut(type_of(seq)->name, 200) + "' object does not support indexing");
            name = getitem(seq, index.get());
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("IndexError"))) rethrow(e);
            break;
        }
        const Str* s = as_str(name.get());
        if (s == nullptr) {
            Ref modname = getattr(v, BELLA_NAME("__name__"));
            if (as_str(modname.get()) == nullptr)
                raise_new("TypeError", "module __name__ must be a string, not " + name_cut(type_of(modname.get())->name, 100));
            raise_new("TypeError", std::string(skip_leading_underscores ? "Key" : "Item") + " in " +
                                       name_arg(modname.get())->text + "." +
                                       (skip_leading_underscores ? "__dict__" : "__all__") + " must be str, not " +
                                       name_cut(type_of(name.get())->name, 100));
        }
        if (skip_leading_underscores && !s->text.empty() && s->text[0] == '_') continue;
        Ref value = getattr(v, intern(s->text));
        if (is_exact_dict(locals)) dict_set(static_cast<Dict*>(locals.object()), name.get(), value.get());
        else setitem(locals, name.get(), value.get());
    }
}

// ---- lazy imports (PEP 810; Objects/lazyimportobject.c and Python/import.c, 3.15.2) ----
// With one thread and D-18's fixed mode: no filter (sys.set_lazy_imports_filter is X-4-02's), and
// sys.lazy_modules, whose only effect is that a program can read it, stops by name: it would hold the start's lazy
// imports, which are not CPython's (D-30; Question 64)
namespace {
LazyImport* as_lazy(Obj v) { return static_cast<LazyImport*>(v.object()); }
bool is_lazy(Obj v) { return is_kind(v, Kind::LazyImport); }

struct RecursionGuard {                          // _Py_EnterRecursiveCallTstate
    RecursionGuard() { detail::enter_frame(); }
    ~RecursionGuard() { detail::leave_frame(); }
};

using PendingChildren = std::unordered_map<std::string, Ref>;
// lazy_pending_submodules: parent's name -> child's name -> the declaration, or None
std::unordered_map<std::string, PendingChildren>& pending_submodules() {
    static auto* table = new std::unordered_map<std::string, PendingChildren>;
    return *table;
}
bool& has_lazy_submodules() {
    static bool any = false;
    return any;
}
std::vector<Obj>& resolving() {                  // ts->lazy_imports: the placeholders being resolved
    static std::vector<Obj> active;
    return active;
}
bool is_resolving(Obj v) { return std::find(resolving().begin(), resolving().end(), v) != resolving().end(); }

// _PyLazyImport_New
Ref lazy_new(bool at_frame, Obj builtins, Obj name, Obj fromlist) {
    if (as_str(name) == nullptr && !is_lazy(name)) raise_new("TypeError", "expected str or lazy_import for name");
    if (fromlist == None()) fromlist = Obj{};
    if (!fromlist.is_unset() && as_str(fromlist) == nullptr && !is_kind(fromlist, Kind::Tuple))
        raise_new("TypeError", "lazy_import: fromlist must be None, a string, or a tuple");
    auto* lz = new LazyImport;
    Ref out = own(lz);
    if (!builtins.is_unset()) lz->builtins = Ref::share(builtins);
    lz->from = Ref::share(name);
    if (!fromlist.is_unset()) lz->attr = Ref::share(fromlist);
    if (at_frame && detail::current_frame() != nullptr) {
        lz->code = detail::current_frame()->code;
        lz->line = detail::current_frame()->line;
    }
    return out;
}

// lazy_import_get_loaded_attr: a concrete attribute of an initialised module, without waiting for
// imports or resolving lazy attributes; a failed lookup is retried at resolution
Ref loaded_attr(Obj name, const Str* attr_name) {
    try {
        Ref mod = get_module(name);
        if (!is_kind(mod.get(), Kind::Module)) return Ref{};
        Ref spec = optional_attr(mod.get(), BELLA_NAME("__spec__"));
        if (spec_is_initializing(spec.get())) return Ref{};
        Ref current = get_module(name);          // an initialization check can replace the module
        if (current.get() != mod.get()) return Ref{};
        Obj v = dict_get(static_cast<Module*>(mod.get().object())->dict, Obj::of(attr_name));
        return v.is_unset() || is_lazy(v) ? Ref{} : Ref::share(v);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("Exception"))) rethrow(e);
        return Ref{};
    }
}

// lazy_import_path: the dotted name of the object that resolving the placeholder returns
std::string lazy_path(LazyImport* m) {
    if (is_lazy(m->from.get())) {
        RecursionGuard guard;
        return lazy_path(as_lazy(m->from.get())) + "." + name_arg(m->attr.get())->text;
    }
    const std::string& from = name_arg(m->from.get())->text;
    Obj attr = m->attr.get();
    if (!attr.is_unset() && (!is_kind(attr, Kind::Tuple) || !static_cast<Tuple*>(attr.object())->items.empty())) return from;
    return from.substr(0, from.find('.'));       // __import__("a.b") returns the top-level package `a`
}
// lazy_import_name
std::string lazy_name(LazyImport* m) {
    if (is_lazy(m->from.get())) return lazy_path(m);
    const std::string& from = name_arg(m->from.get())->text;
    Obj attr = m->attr.get();
    if (!attr.is_unset() && (!is_kind(attr, Kind::Tuple) || !static_cast<Tuple*>(attr.object())->items.empty())) return from + "...";
    return from;
}

// _PyEval_ImportNameWithImport
Ref import_with(Obj f, Obj name, Obj globals, Obj locals, Obj fromlist, std::int64_t level) {
    if (f == import_func()) return import_module_level(name, globals, locals, fromlist, level);
    return invoke(f, {name, globals, locals, fromlist, Obj::small(level)});
}

Ref lazy_resolve_impl(Obj lazy, Ref* imported_module);

// lazy_import_resolve_result: a placeholder an import hook or an attribute lookup returned
Ref lazy_resolve_result(Ref obj) { return is_lazy(obj.get()) ? lazy_resolve_impl(obj.get(), nullptr) : obj; }

// lazy_import_replay_from: the attributes recorded from the root to lz, on the module the root's
// import returned
Ref lazy_replay_from(Obj mod, LazyImport* lz) {
    if (!is_lazy(lz->from.get())) return Ref::share(mod);
    RecursionGuard guard;
    Ref from = lazy_replay_from(mod, as_lazy(lz->from.get()));
    return lazy_resolve_result(import_from(from.get(), intern(name_arg(lz->attr.get())->text)));
}

// lazy_import_add_exception_cause: the resolution error keeps its chain and gets the declaration:
// a note when it has a chain already, else an ImportError as its cause, with a traceback entry
void lazy_add_exception_cause(LazyImport* lz, Obj exc) {
    if (lz->code == nullptr || lz->line < 0 || !is_exception_instance(exc)) return;
    std::string name = lazy_name(lz);
    Obj suppress = exception_field(exc, "__suppress_context__");
    if (!exception_field(exc, "__cause__").is_unset() || !exception_field(exc, "__context__").is_unset() ||
        suppress == boolean(true)) {
        Ref note = str_new("lazy import of '" + name + "' declared in " + lz->code->name + " at " + lz->code->filename + ":" +
                           std::to_string(lz->line));
        Ref notes = optional_attr(exc, BELLA_NAME("__notes__"));
        if (notes.get().is_unset()) {
            notes = list_new({});
            setattr(exc, BELLA_NAME("__notes__"), notes.get());
        } else if (truth(compare(CmpOp::In, note.get(), notes.get()).get())) {
            return;
        }
        if (is_kind(notes.get(), Kind::List)) list_append(notes.get(), note.get());
        return;
    }
    Ref msg = str_new("lazy import of '" + name + "' raised an exception during resolution");
    Ref cause = invoke(Obj::of(exception_class("ImportError")), {msg.get()});
    Ref tb = own(new Traceback(lz->code, lz->line, Ref{}));      // _PyTraceback_Add
    set_exception_field(cause.get(), "__traceback__", tb.get());
    set_exception_field(exc, "__cause__", cause.get());          // PyException_SetCause
    set_exception_field(exc, "__suppress_context__", boolean(true));
}

// lazy_import_resolve_impl
Ref lazy_resolve_impl(Obj lazy, Ref* imported_module) {
    Ref held = Ref::share(lazy);
    LazyImport* lz = as_lazy(lazy);
    // the placeholder IMPORT_NAME left, and the first lookup on it
    LazyImport* root = lz;
    LazyImport* first = nullptr;
    while (is_lazy(root->from.get())) {
        first = root;
        root = as_lazy(root->from.get());
    }
    if (is_resolving(lazy)) {
        Ref text = str_new(lazy_name(lz));
        Ref exc = import_error("ImportCycleError", "cannot import name " + quoted(text.get()) + " (most likely due to a circular import)",
                               root->from.get(), Obj{}, Obj{});
        raise(exc.get());
    }
    RecursionGuard guard;
    resolving().push_back(lazy);
    auto done = [&] { resolving().erase(std::find(resolving().begin(), resolving().end(), lazy)); };
    Ref obj;
    try {
        // `from a import b, c`: import only the name being resolved; an empty tuple stays for hooks
        Obj root_attr = root->attr.get();
        Ref fromlist;
        if (first != nullptr && is_kind(root_attr, Kind::Tuple) && !static_cast<Tuple*>(root_attr.object())->items.empty())
            fromlist = tuple_new({first->attr.get()});
        else
            fromlist = root_attr.is_unset() ? none_ref() : Ref::share(root_attr);
        detail::FrameRecord* frame = detail::current_frame();
        Obj globals = frame != nullptr ? Obj::of(frame->module->dict) : None();     // PyEval_GetGlobals
        Ref f = mapping_get(root->builtins.get(), Obj::of(BELLA_NAME("__import__")));
        if (f.get().is_unset()) raise_new("ImportError", "__import__ not found");
        bool default_import = f.get() == import_func();
        Ref name = Ref::share(root->from.get());
        Obj list = fromlist.get();
        if (first == nullptr && (list == None() || (is_kind(list, Kind::Tuple) && static_cast<Tuple*>(list.object())->items.empty())) &&
            default_import && root->builtins.get() == Obj::of(builtins_module()->dict)) {
            // A plain import binds the root package; its pending children are imported separately,
            // when their attributes are accessed. Aliased or non-package parents stay eager.
            const std::string n = name_arg(name.get())->text;
            std::size_t dot = n.find('.');
            if (dot != std::string::npos) {
                bool regular = true, complete = true;
                for (std::size_t i = dot; i != std::string::npos && regular; i = n.find('.', i + 1)) {
                    std::string prefix_text = n.substr(0, i);
                    Ref prefix = str_new(prefix_text);
                    Ref cached = loaded_attr(prefix.get(), BELLA_NAME("__name__"));
                    if (cached.get().is_unset()) {
                        complete = false;
                        break;
                    }
                    Ref path = loaded_attr(prefix.get(), BELLA_NAME("__path__"));
                    const Str* cached_name = as_str(cached.get());
                    regular = !path.get().is_unset() && cached_name != nullptr && cached_name->text == prefix_text;
                }
                Ref loaded = loaded_attr(name.get(), BELLA_NAME("__name__"));
                if (regular && (!complete || loaded.get().is_unset())) name = str_new(n.substr(0, dot));
            }
        }
        obj = import_with(f.get(), name.get(), globals, globals, fromlist.get(), 0);
        bool whole = name.get() == root->from.get();
        if (!whole) {
            root->active = true;
            has_lazy_submodules() = true;
            bool package = is_kind(obj.get(), Kind::Module) &&
                           !dict_get(static_cast<Module*>(obj.get().object())->dict, Obj::of(BELLA_NAME("__path__"))).is_unset();
            if (!package) obj = import_with(f.get(), root->from.get(), globals, globals, fromlist.get(), 0);
        } else if (default_import) {
            clear_lazy_submodule(name_arg(name.get())->text, false);
        }
        obj = lazy_resolve_result(std::move(obj));
        // the normal importer may publish this module on its parent; a hook keeps control of its own
        if (imported_module != nullptr && is_kind(obj.get(), Kind::Module) && default_import) *imported_module = obj;
        if (first != nullptr) {                  // the hook's and the root's result stay alive for the lookups
            Ref from = std::move(obj);
            obj = lazy_replay_from(from.get(), lz);
        }
    } catch (const PyError& e) {
        done();
        lazy_add_exception_cause(lz, e.exc.get());
        rethrow(e);
    } catch (...) {
        done();
        throw;
    }
    done();
    return obj;
}

// _PyLazyImport_LoadChild: a pending child resolved as an aliased import, keeping its declaration
Ref lazy_load_child(Obj declaration, Obj name) {
    LazyImport* source = as_lazy(declaration);
    const std::string n = name_arg(name)->text;
    Ref lz = lazy_new(false, source->builtins.get(), name, Obj{});
    std::size_t dot = n.find('.');
    while (dot != std::string::npos) {
        std::size_t start = dot + 1;
        dot = n.find('.', start);
        Ref attr = str_new(n.substr(start, dot == std::string::npos ? std::string::npos : dot - start));
        lz = lazy_new(false, Obj{}, lz.get(), attr.get());
    }
    LazyImport* child = as_lazy(lz.get());
    child->code = source->code;
    child->line = source->line;
    Ref result = lazy_resolve_impl(lz.get(), nullptr);
    if (is_kind(result.get(), Kind::Module) && name_arg(source->from.get())->text != n &&
        dict_get(static_cast<Module*>(result.get().object())->dict, Obj::of(BELLA_NAME("__path__"))).is_unset())
        return lazy_load_child(declaration, source->from.get());   // a non-package must still reject an invalid dotted import
    return result;
}

// _PyDict_ReplaceItemIf: namespace[name] = value if it still holds `expected`
bool replace_if(Dict* d, const Str* name, Obj expected, Obj value) {
    if (dict_get(d, Obj::of(name)) != expected) return false;
    dict_set(d, Obj::of(name), value);
    return true;
}

// lazy_import_replace_child: loading pkg.child can replace a placeholder in pkg.child with the
// module before a from-import retrieves the value that belongs in that binding
void lazy_replace_child(Obj placeholder, const Str* name, Dict* ns, Obj child, Obj value) {
    LazyImport* root = as_lazy(placeholder);
    if (!is_lazy(root->from.get())) return;
    while (is_lazy(root->from.get())) root = as_lazy(root->from.get());
    const std::string& from = name_arg(root->from.get())->text;
    std::size_t dot = from.rfind('.');
    if (dot == std::string::npos || from.substr(dot + 1) != name->text) return;
    Ref parent_name = str_new(from.substr(0, dot));
    Ref parent = get_module(parent_name.get());
    if (is_kind(parent.get(), Kind::Module) && static_cast<Module*>(parent.get().object())->dict == ns)
        replace_if(ns, name, child, value);
}

// _PyImport_LazyImportModuleLevelObject (no filter: D-18)
Ref lazy_import_module_level(Obj name, Obj builtins, Obj globals, Obj fromlist, std::int64_t level) {
    if (as_str(name) == nullptr) raise_new("TypeError", "module name must be a string, got " + fully_qualified_name(type_of(name)));
    if (level < 0) raise_new("ValueError", "level must be >= 0");
    Ref abs_name = absolute_name(name, globals, level);
    detail::FrameRecord* frame = detail::current_frame();
    if (frame == nullptr || std::string_view(frame->code->name) != "<module>")   // f_globals != f_locals: the frame's, not the argument's
        raise_new("SyntaxError", "'lazy import' is only allowed at module level");   // RL-277: a stop until SyntaxError existed
    Ref list = fromlist.is_unset() ? none_ref() : as_str(fromlist) != nullptr ? tuple_new({fromlist}) : Ref::share(fromlist);
    if (is_kind(list.get(), Kind::Tuple))        // the entire fromlist, before registering any pending imports
        for (Obj item : static_cast<Tuple*>(list.get().object())->items)
            if (as_str(item) == nullptr) raise_new("TypeError", "Item in ``from list'' must be str, not " + name_cut(type_of(item)->name, 200));
    Ref res = lazy_new(true, builtins, abs_name.get(), list.get());
    Ref existing = get_module(abs_name.get());
    const std::string& abs = name_arg(abs_name.get())->text;
    if (is_kind(list.get(), Kind::Tuple) && !static_cast<Tuple*>(list.get().object())->items.empty()) {
        for (Obj item : static_cast<Tuple*>(list.get().object())->items) {
            // register_from_lazy_on_parent: IMPORT_FROM returns stored attributes directly
            if (is_kind(existing.get(), Kind::Module) &&
                !dict_get(static_cast<Module*>(existing.get().object())->dict, item).is_unset())
                continue;
            register_lazy_on_parent(abs + "." + name_arg(item)->text, None());
        }
    } else {
        register_lazy_on_parent(abs, res.get());
    }
    return res;
}
}  // namespace

// register_lazy_on_parent: each parent-child relationship of a lazily imported name; a parent's
// attribute access then finds the child pending (_PyImport_TryLoadLazySubmodule)
void register_lazy_on_parent(const std::string& name, Obj source) {
    std::size_t end = name.size();
    for (;;) {
        std::size_t dot = end == 0 ? std::string::npos : name.rfind('.', end - 1);
        if (dot == std::string::npos) return;
        PendingChildren& children = pending_submodules()[name.substr(0, dot)];
        std::string child = name.substr(dot + 1, end - dot - 1);
        Ref fullname = str_new(name.substr(0, end));
        Ref cached = get_module(fullname.get());
        Obj value = !cached.get().is_unset() && cached.get() != None() ? None() : source;
        if (source == None()) children.try_emplace(child, Ref::share(value));
        else children[child] = Ref::share(value);
        end = dot;
    }
}

// _PyImport_ClearLazySubmodule: release completed declarations, retaining names while their parent
// may fail; a cached eager import also restores a child removed after failed validation
void clear_lazy_submodule(const std::string& name, bool bind) {
    if (pending_submodules().empty()) return;
    std::size_t dot = name.rfind('.');
    if (dot == std::string::npos) return;
    auto parent_entry = pending_submodules().find(name.substr(0, dot));
    if (parent_entry == pending_submodules().end()) return;
    PendingChildren& children = parent_entry->second;
    std::string child = name.substr(dot + 1);
    if (!children.contains(child)) return;
    auto still_initializing = [](Obj module) {
        if (module.is_unset()) return false;
        Ref spec = optional_attr(module, BELLA_NAME("__spec__"));
        return spec_is_initializing(spec.get());
    };
    Ref full = str_new(name), parent_name = str_new(name.substr(0, dot));
    try {
        Ref loaded = get_module(full.get());
        if (still_initializing(loaded.get())) return;
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("Exception"))) rethrow(e);
        return;
    }
    Ref module = get_module(parent_name.get());
    bool initializing = still_initializing(module.get());
    if (bind && !initializing && is_kind(module.get(), Kind::Module) && children.contains(child)) {
        Ref value = get_module(full.get());
        Dict* d = static_cast<Module*>(module.get().object())->dict;
        Ref key = str_new(child);
        if (!value.get().is_unset() && value.get() != None() && dict_get(d, key.get()).is_unset()) dict_set(d, key.get(), value.get());
    }
    if (initializing) children[child] = none_ref();
    else children.erase(child);
}

// _imp._set_lazy_attributes: (sys.lazy_modules, left out,) and the name's pending entry
Ref i_bella_set_lazy_attributes(Obj, Args a) {
    positional_only(a, "_bella_set_lazy_attributes", 2, 2);
    clear_lazy_submodule(name_arg(a.pos(1))->text, false);
    return none_ref();
}

// _PyImport_TryLoadLazySubmodule
Ref try_load_lazy_submodule(Module* m, const Str* attr_name, bool suppress, bool& recheck_dict) {
    recheck_dict = false;
    Obj mod_name = dict_get(m->dict, Obj::of(BELLA_NAME("__name__")));
    if (mod_name.is_unset() || as_str(mod_name) == nullptr) return Ref{};
    auto parent_entry = pending_submodules().find(name_arg(mod_name)->text);
    if (parent_entry == pending_submodules().end()) return Ref{};
    recheck_dict = true;
    std::string parent_text = parent_entry->first;
    auto child_entry = parent_entry->second.find(attr_name->text);
    if (child_entry == parent_entry->second.end()) return Ref{};
    Ref source = child_entry->second;
    Ref full = str_new(parent_text + "." + attr_name->text);
    auto children = [&]() -> PendingChildren& { return pending_submodules()[parent_text]; };   // the map may have grown
    Ref mod;
    try {
        // Match eager from-imports: accept a partial module in an import cycle.
        if (source.get() != None() && !suppress &&
            (as_lazy(source.get())->active || dict_get(m->dict, Obj::of(BELLA_NAME("__getattr__"))).is_unset())) {
            mod = lazy_load_child(source.get(), full.get());
        } else {
            mod = get_initialized_module(full.get());
            if (mod.get().is_unset() || mod.get() == None())
                mod = call_bootstrap("_find_and_load_lazy_submodule", {full.get(), import_func()});
        }
    } catch (const PyError& e) {
        Ref loaded = get_module(full.get());
        if (!loaded.get().is_unset() && loaded.get() != None()) {
            if (dict_get(m->dict, Obj::of(attr_name)) == loaded.get()) dict_del(m->dict, Obj::of(attr_name));
            children().try_emplace(attr_name->text, source);
        }
        remove_importlib_frames(e.exc.get());     // _PyImport_TryLoadLazySubmodule's, as the import statement's
        rethrow(e);
    }
    // missing children stay pending: a finder may provide them later
    if (mod.get().is_unset() || mod.get() == None()) return Ref{};
    bool initializing = false;
    try {
        Ref spec = optional_attr(mod.get(), BELLA_NAME("__spec__"));
        initializing = spec_is_initializing(spec.get());
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("Exception"))) rethrow(e);
    }
    if (!initializing) {
        dict_set(m->dict, Obj::of(attr_name), mod.get());
        children().erase(attr_name->text);
    }
    return mod;
}

// _PyEval_LazyImportFrom
// a module's lazy import of another by name, for a namespace the runtime fills itself (_frozen_importlib_external's `_os`)
Ref lazy_import_of(const char* name) { return lazy_new(false, Obj::of(builtins_module()->dict), Obj::of(intern(name)), Obj{}); }
Ref lazy_import_from(Obj v, const Str* name) {
    LazyImport* lz = as_lazy(v);
    // only `from a import b` can take b off an already imported a; `import a.b as c` imports a.b first
    Obj attr = lz->attr.get();
    if (is_kind(attr, Kind::Tuple) && !static_cast<Tuple*>(attr.object())->items.empty()) {
        Ref found = loaded_attr(lz->from.get(), name);
        if (!found.get().is_unset()) return found;
    }
    return lazy_new(true, Obj{}, v, Obj::of(name));
}

// _PyLazyImport_Reify: resolved, and the namespace, if it still holds the placeholder, gets the result
Ref lazy_reify(Obj placeholder, const Str* name, Obj ns) {
    Ref held = Ref::share(placeholder);
    Ref imported;
    Ref value = lazy_resolve_impl(placeholder, &imported);
    if (is_exact_dict(ns)) {
        Dict* d = static_cast<Dict*>(ns.object());
        if (!replace_if(d, name, placeholder, value.get()) && !imported.get().is_unset())
            lazy_replace_child(placeholder, name, d, imported.get(), value.get());
    } else if (!is_kind(ns, Kind::Dict) && type_lookup(type_of(ns), BELLA_NAME("__setitem__")).is_unset() &&
               type_lookup(type_of(ns), BELLA_NAME("__delitem__")).is_unset()) {
        // Either method supplies mp_ass_subscript, even when assignment will raise AttributeError.
        return value;                            // a read-only namespace resolves without caching
    } else {
        Ref current = mapping_get(ns, Obj::of(name));
        if (current.get() == placeholder) mapping_set(ns, Obj::of(name), value.get());
    }
    return value;
}

// lazy_import_getattro: the generic lookup, with its own message
Ref lazy_getattr_given(Obj lazy, const Str* name, const Str* given) {
    ClassObject* c = type_of(lazy);
    Obj found = type_lookup(c, name);
    if (!found.is_unset()) return descr_get(found, lazy, Obj::of(c));
    refuse_absent_attribute(lazy, name);
    Ref text = str_new(lazy_name(as_lazy(lazy)));
    raise_new("AttributeError", "cannot access attribute " + quoted(Obj::of(given)) + " on unresolved lazy import " + quoted(text.get()));
}
Ref lazy_getattr(Obj lazy, const Str* name) {
    return lazy_getattr_given(lazy, name, name);
}
namespace {
Ref lazy_repr_m(Obj self, Args a) {
    dunder_args(self, a, "__repr__", 0);         // a slot wrapper's check (review F48, RL-1055)
    return str_new("<lazy_import '" + lazy_name(as_lazy(self)) + "'>");
}
Ref lazy_resolve_m(Obj self, Args a) {           // lazy_import.resolve(): METH_NOARGS
    if (a.nkw != 0) raise_new("TypeError", "lazy_import.resolve() takes no keyword arguments");
    if (a.npos != 0) raise_new("TypeError", "lazy_import.resolve() takes no arguments (" + std::to_string(a.npos) + " given)");
    return lazy_resolve_impl(self, nullptr);
}
}  // namespace

// builtins.__lazy_import__(name, globals=None, locals=None, fromlist=None, level=0)
Ref b_lazy_import(Obj, Args a) {
    static const char* const params[] = {"name", "globals", "locals", "fromlist", "level"};
    Obj given[5] = {};
    if (a.npos + a.nkw > 5) raise_new("TypeError", "__lazy_import__() takes at most 5 arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    for (std::size_t i = 0; i < a.npos; ++i) given[i] = a.pos(i);
    for (std::size_t k = 0; k < a.nkw; ++k) {
        std::size_t j = 0;
        while (j < 5 && a.kwnames[k]->text != params[j]) ++j;
        if (j == 5) unexpected_keyword("__lazy_import__()", a.kwnames[k], {"name", "globals", "locals", "fromlist", "level"});
        if (!given[j].is_unset())
            raise_new("TypeError", std::string("argument for __lazy_import__() given by name ('") + params[j] + "') and position (" + std::to_string(j + 1) + ")");
        given[j] = a.kw(k);
    }
    if (given[0].is_unset()) raise_new("TypeError", "__lazy_import__() missing required argument 'name' (pos 1)");
    std::int64_t level = given[4].is_unset() ? 0 : level_value(given[4]);
    Obj globals = given[1];
    if (globals.is_unset()) {
        detail::FrameRecord* frame = detail::current_frame();
        if (frame == nullptr) raise_new("TypeError", "__lazy_import__() missing globals when called without a frame");
        globals = Obj::of(frame->module->dict);
    }
    if (!is_kind(globals, Kind::Dict)) raise_new("TypeError", "expect dict for globals, got " + fully_qualified_name(type_of(globals)));
    Obj builtins = dict_get(static_cast<Dict*>(globals.object()), Obj::of(BELLA_NAME("__builtins__")));
    if (builtins.is_unset()) raise_new("ValueError", "unable to get builtins for lazy import");
    if (is_kind(builtins, Kind::Module)) builtins = Obj::of(static_cast<Module*>(builtins.object())->dict);
    return lazy_import_module_level(given[0], builtins, globals, given[3], level);
}

// ---- the module type (Objects/moduleobject.c) ----
namespace {
// module_get_resolved_dict_item: an item of the namespace, a lazy import resolved; one this thread
// is resolving reads as absent
Ref resolved_dict_item(Dict* d, const Str* name) {
    Obj v = dict_get(d, Obj::of(name));
    if (v.is_unset()) return Ref{};
    if (!is_lazy(v)) return Ref::share(v);
    if (is_resolving(v)) return Ref{};
    return lazy_reify(v, name, Obj::of(d));
}
}  // namespace

// _Py_module_getattro_impl: the generic lookup with the module's dict; a pending lazy submodule; the
// module's own __getattr__ (PEP 562); then CPython's message for why the name is missing. With
// `suppress` (PyObject_GetOptionalAttr) an absent attribute is Unset, not an AttributeError.
Ref module_getattr_given(Obj obj, const Str* name, bool suppress, const Str* given) {
    auto* m = static_cast<Module*>(obj.object());
    ClassObject* c = type_of(obj);
    Obj found = type_lookup(c, name);
    Ref attr;
    bool data = !found.is_unset() && is_data_descriptor(found);
    try {
        if (data) {
            attr = descr_get(found, obj, Obj::of(c));
        } else {
            Obj v = dict_get(program_dict(m), Obj::of(given));
            if (!v.is_unset() && bootstrap_hides(m, name)) v = Obj{};   // the runtime's own, in a module of the import system: no attribute of it
            if (!v.is_unset()) attr = Ref::share(v);
            else if (!found.is_unset()) attr = descr_get(found, obj, Obj::of(c));
        }
    } catch (const PyError& e) {
        if (!is_attribute_error(e)) rethrow(e);
    }
    if (attr.get().is_unset()) {
        bool recheck_dict = false;
        attr = try_load_lazy_submodule(m, name, suppress, recheck_dict);
        if (!attr.get().is_unset()) return attr;
        // a load may have bound the child and removed its pending entry after the first lookup
        if (recheck_dict && (found.is_unset() || !has_descr_get(found))) {
            Obj v = dict_get(program_dict(m), Obj::of(given));
            if (!v.is_unset()) attr = Ref::share(v);
        }
    }
    if (!attr.get().is_unset()) {
        if (!is_lazy(attr.get())) return attr;
        if (suppress && is_resolving(attr.get())) return Ref{};   // only direct reentry means unavailable
        return lazy_reify(attr.get(), name, Obj::of(program_dict(m)));
    }
    refuse_absent_attribute(obj, name);          // before the module's own __getattr__: a name CPython's module has never reaches it
    Ref hook = resolved_dict_item(program_dict(m), BELLA_NAME("__getattr__"));
    if (!hook.get().is_unset()) {
        if (suppress && is_kind(hook.get(), Kind::PyFunction) && is_exact_str(Obj::of(given)) && name->text != "__version__") {
            const Code* code = as_function(hook.get())->code;
            if (code == zlib_getattr || code == decimal_getattr) return Ref{};
        }
        Ref name_ref = Ref::share(Obj::of(given));
        try {
            return invoke(hook.get(), {name_ref.get()});
        } catch (const PyError& e) {
            if (!suppress || !is_attribute_error(e)) rethrow(e);
            return Ref{};
        }
    }
    if (suppress) return Ref{};
    Obj mod_name = dict_get(m->dict, Obj::of(BELLA_NAME("__name__")));
    if (mod_name.is_unset() || as_str(mod_name) == nullptr)
        raise_new("AttributeError", "module has no attribute '" + name->text + "'");
    const std::string& mn = name_arg(mod_name)->text;
    Ref spec = Ref::share(dict_get(m->dict, Obj::of(BELLA_NAME("__spec__"))));
    if (spec.get().is_unset()) raise_new("AttributeError", "module '" + mn + "' has no attribute '" + name->text + "'");
    Ref origin = spec_file_origin(spec.get());
    bool shadowing = possibly_shadowing(origin.get());
    if (shadowing && is_stdlib_name(mod_name))
        raise_new("AttributeError", "module '" + mn + "' has no attribute '" + name->text + "' (consider renaming '" +
                                             name_arg(origin.get())->text + "' since it has the same name as the standard "
                                             "library module named '" + mn + "' and prevents importing that standard library module)");
    if (spec_is_initializing(spec.get())) {
        if (shadowing)
            raise_new("AttributeError", "module '" + mn + "' has no attribute '" + name->text + "' (consider renaming '" +
                                                 name_arg(origin.get())->text + "' if it has the same name as a library you intended to import)");
        if (!origin.get().is_unset())
            raise_new("AttributeError", "partially initialized module '" + mn + "' from '" + name_arg(origin.get())->text +
                                                 "' has no attribute '" + name->text + "' (most likely due to a circular import)");
        raise_new("AttributeError", "partially initialized module '" + mn + "' has no attribute '" + name->text +
                                             "' (most likely due to a circular import)");
    }
    // _PyModuleSpec_IsUninitializedSubmodule: a submodule still loading
    Ref pending = optional_attr(spec.get(), BELLA_NAME("_uninitialized_submodules"));
    if (!pending.get().is_unset()) {
        Ref in = compare(CmpOp::In, Obj::of(given), pending.get());
        if (truth(in.get()))
            raise_new("AttributeError", "cannot access submodule '" + name->text + "' of module '" + mn +
                                                 "' (most likely due to a circular import)");
    }
    raise_new("AttributeError", "module '" + mn + "' has no attribute '" + name->text + "'");
}

Ref module_getattr(Obj obj, const Str* name, bool suppress) {
    return module_getattr_given(obj, name, suppress, name);
}

namespace {
Module* as_module(Obj self, const char* method) {
    if (!is_kind(self, Kind::Module))
        raise_new("TypeError", std::string("descriptor '") + method + "' requires a 'module' object but received a '" +
                                   name_cut(type_of(self)->name, 100) + "'");
    return static_cast<Module*>(self.object());
}
}  // namespace

// ModuleType's __annotate__ and __annotations__ (module_get_annotate, module_set_annotate, module_get_annotations,
// module_set_annotations). __annotations__ is computed by calling __annotate__(1) and kept in the module's dict, unless the module
// is still initialising; storing either drops the other.
Ref module_annotate_get(Obj self) {
    Module* m = as_module(self, "__annotate__");
    Obj annotate = dict_get(m->dict, Obj::of(BELLA_NAME("__annotate__")));
    if (annotate.is_unset()) {
        dict_set(m->dict, Obj::of(BELLA_NAME("__annotate__")), None());
        return none_ref();
    }
    return Ref::share(annotate);
}
void module_annotate_set(Obj self, Obj value) {
    Module* m = as_module(self, "__annotate__");
    if (value.is_unset()) raise_new("TypeError", "cannot delete __annotate__ attribute");
    if (value != None() && !is_callable(value)) raise_new("TypeError", "__annotate__ must be callable or None");
    dict_set(m->dict, Obj::of(BELLA_NAME("__annotate__")), value);
    if (value != None()) dict_del(m->dict, Obj::of(BELLA_NAME("__annotations__")));
}
Ref module_annotations_get(Obj self) {
    Module* m = as_module(self, "__annotations__");
    Ref held = Ref::share(Obj::of(m->dict));
    if (Obj kept = dict_get(m->dict, Obj::of(BELLA_NAME("__annotations__"))); !kept.is_unset()) return Ref::share(kept);
    Ref spec = Ref::share(dict_get(m->dict, Obj::of(BELLA_NAME("__spec__"))));
    bool initializing = spec_is_initializing(spec.get());
    Ref annotate = Ref::share(dict_get(m->dict, Obj::of(BELLA_NAME("__annotate__"))));
    Ref annotations;
    if (!annotate.get().is_unset() && is_callable(annotate.get())) {
        annotations = invoke(annotate.get(), {Obj::small(1)});
        if (!is_kind(annotations.get(), Kind::Dict))
            raise_new("TypeError", "__annotate__() must return a dict, not " + fully_qualified_name(type_of(annotations.get())));
    } else {
        annotations = dict_new();
    }
    if (!initializing) dict_set(m->dict, Obj::of(BELLA_NAME("__annotations__")), annotations.get());
    return annotations;
}
void module_annotations_set(Obj self, Obj value) {
    Module* m = as_module(self, "__annotations__");
    if (!value.is_unset()) dict_set(m->dict, Obj::of(BELLA_NAME("__annotations__")), value);
    else if (!dict_del(m->dict, Obj::of(BELLA_NAME("__annotations__")))) raise_new("AttributeError", "__annotations__");
    dict_del(m->dict, Obj::of(BELLA_NAME("__annotate__")));
}

Ref module_repr_m(Obj self, Args a) {            // module_repr: importlib._bootstrap._module_repr
    dunder_args(self, a, "__repr__", 0);         // a slot wrapper's check (review F48, RL-1055)
    as_module(self, "__repr__");
    return call_bootstrap("_module_repr", {self});
}
Ref module_dir_m(Obj self, Args a) {             // module_dir: __dir__ from the namespace, else its keys
    dunder_args(self, a, "__dir__", 0);          // METH_NOARGS (RL-1055)
    Module* m = as_module(self, "__dir__");
    if (is_bootstrap_prelude(m)) refuse_bootstrap_namespace(m);
    Ref dirfunc = resolved_dict_item(m->dict, BELLA_NAME("__dir__"));
    if (!dirfunc.get().is_unset()) return invoke(dirfunc.get(), {});
    Ref keys = list_new({});                     // PyDict_Keys: no key is hashed or compared (RL-947)
    for (auto& e : m->dict->entries)
        if (!e.key.is_unset()) list_append(keys.get(), e.key);
    if (std::string_view native = native_module_name(m); !native.empty()) {
        // a native module has CPython's names, whichever it has written: those not written yet, found missing by their text among
        // the str keys (a subclass's read as stored, no method called), and none the program deleted, each where CPython's
        // namespace has it, among the keys that are still in that order (RL-951); after them, the names the program added
        std::unordered_set<std::string_view> present;
        for (auto& e : m->dict->entries)
            if (const Str* s = e.key.is_unset() ? nullptr : as_str(e.key)) present.insert(s->text);
        std::vector<std::string_view> order = cpython_order_of(native);
        std::unordered_map<std::string_view, std::size_t> rank;
        for (std::string_view n : order) rank.emplace(n, rank.size());
        std::vector<std::string_view> missing;
        for (std::string_view n : order)
            if (!present.contains(n) && !was_filled(m, n)) missing.push_back(n);
        Ref merged = list_new({});
        std::size_t next = 0, last = 0;
        bool ordered = true;
        auto* list = static_cast<List*>(keys.get().object());
        for (Obj k : list->items) {
            const Str* s = as_str(k);
            auto found = s == nullptr ? rank.end() : rank.find(s->text);
            if (ordered && found != rank.end() && found->second >= last) {
                for (; next < missing.size() && rank[missing[next]] < found->second; ++next)
                    list_append(merged.get(), Obj::of(intern(missing[next])));
                last = found->second;
            } else if (ordered) {
                ordered = false;
                for (; next < missing.size(); ++next) list_append(merged.get(), Obj::of(intern(missing[next])));
            }
            list_append(merged.get(), k);
        }
        for (; next < missing.size(); ++next) list_append(merged.get(), Obj::of(intern(missing[next])));
        return merged;
    }
    return keys;
}
Ref module_dict_get(Obj self) {
    Module* m = as_module(self, "__dict__");
    if (is_bootstrap_prelude(m)) refuse_bootstrap_namespace(m);
    return Ref::share(Obj::of(program_dict(m)));
}
Ref module_new_m(Obj, Args a) {                  // ModuleType(name, doc=None): __new__ makes it empty
    if (a.npos < 1 || !is_kind(a.pos(0), Kind::Class) || static_cast<ClassObject*>(a.pos(0).object()) != types().module)
        throw NotImplemented("a subclass of the module type (step 3b)");
    auto* m = new Module("?", true);              // a module of the program's: counted (Question 36)
    dict_del(m->dict, Obj::of(BELLA_NAME("__name__")));
    return Ref::share(Obj::of(m));
}
Ref module_init_m(Obj self, Args a) {            // module___init___impl: module_init_dict
    Module* m = as_module(self, "__init__");
    Obj name, doc;
    if (a.npos > 2) raise_new("TypeError", "module() takes at most 2 arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    if (a.npos >= 1) name = a.pos(0);
    if (a.npos >= 2) doc = a.pos(1);
    const Str* unknown = nullptr;
    for (std::size_t k = 0; k < a.nkw; ++k) {    // _PyArg_UnpackKeywords: by name and position, then missing, then unknown
        std::string_view kn = a.kwnames[k]->text;
        if (kn == "name" || kn == "doc") {
            Obj& slot = kn == "name" ? name : doc;
            if (!slot.is_unset())
                raise_new("TypeError", "argument for module() given by name ('" + std::string(kn) + "') and position (" + (kn == "name" ? "1" : "2") + ")");
            slot = a.kw(k);
        } else if (unknown == nullptr) {
            unknown = a.kwnames[k];
        }
    }
    if (!name.is_unset() && unknown != nullptr) unexpected_keyword("module()", unknown, {"name", "doc"});
    if (name.is_unset()) raise_new("TypeError", "module() missing required argument 'name' (pos 1)");
    if (as_str(name) == nullptr) raise_new("TypeError", "module() argument 'name' must be str, not " + bad_argument_type(name));
    dict_set(m->dict, Obj::of(BELLA_NAME("__name__")), name);
    dict_set(m->dict, Obj::of(BELLA_NAME("__doc__")), doc.is_unset() ? None() : doc);
    dict_set(m->dict, Obj::of(BELLA_NAME("__package__")), None());
    dict_set(m->dict, Obj::of(BELLA_NAME("__loader__")), None());
    dict_set(m->dict, Obj::of(BELLA_NAME("__spec__")), None());
    if (is_exact_str(name)) m->name = Ref::share(name);   // md_name: an exact str's only, else the namespace alone holds it (RL-943)
    return none_ref();
}

// dir(obj): type(obj).__dir__(obj), as a sorted list (PyObject_Dir, _dir_object)
Ref b_dir(Obj, Args a) {
    clinic(a, "dir", "dir", 0, 1);               // PyArg_UnpackTuple (RL-1055)
    if (a.npos == 0) {                           // _dir_locals: the sorted keys of the calling frame's locals
        Ref locals = frame_locals("dir()");
        Ref names;
        if (is_exact_dict(locals.get())) {
            names = invoke(Obj::of(types().list), {locals.get()});   // PyDict_Keys
        } else {                                 // PyMapping_Keys: the mapping's own keys(), as a list
            names = invoke(getattr(locals.get(), BELLA_NAME("keys")).get(), Args{});
            if (!is_exact_list(names.get())) {   // method_output_as_list replaces only the first GetIter's TypeError (RL-491)
                Ref it;
                try {
                    it = iter(names.get());
                } catch (const PyError& e) {
                    if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
                }
                if (it.get().is_unset()) {       // _PyErr_Format clears the old error first. Its finalisers can rename either type.
                    raise_new("TypeError", fully_qualified_name(type_of(locals.get())) + ".keys() must return an iterable, not " +
                                               fully_qualified_name(type_of(names.get())));
                }
                names = Ref{};                   // release the result before PySequence_List takes the iterator's iterator
                names = invoke(Obj::of(types().list), {it.get()});
            }
        }
        list_sort_m(names.get(), Args{});        // PyList_Sort
        return names;
    }
    Obj obj = a.pos(0);
    bool found = false;
    Ref result = call_special(obj, "__dir__", {}, &found);
    if (!found) {
        refuse_absent_attribute(obj, BELLA_NAME("__dir__"));
        raise_new("TypeError", "object does not provide __dir__");
    }
    Ref list = invoke(Obj::of(types().list), {result.get()});   // PySequence_List, then PyList_Sort: a name's own __lt__ (RL-1052)
    list_sort_m(list.get(), Args{});
    return list;
}

namespace {
void method(ClassObject* c, const char* name, NativeFn fn, Binding b = Binding::Method) {
    auto* f = new Builtin(name, fn, Obj{}, b);
    f->owner = c;
    f->flags |= IMMORTAL;                        // owned by the type, which lives as long as the program
    c->attrs.set(N(name), Obj::of(f));
}
}  // namespace

void init_capsule();   // unicodedata.cpp: PyCapsule_Type
void init_imports(Module* sys) {
    sys_module() = sys;
    init_capsule();
    ClassObject* mt = types().module;
    method(mt, "__new__", module_new_m, Binding::Function);
    method(mt, "__init__", module_init_m);
    method(mt, "__repr__", module_repr_m);
    method(mt, "__dir__", module_dir_m);
    mt->attrs.set(BELLA_NAME("__dict__"), Obj::of(new GetSet("__dict__", mt, module_dict_get, nullptr)));
    for (auto [name, get, set] : {std::tuple{"__annotations__", module_annotations_get, module_annotations_set},
                                  std::tuple{"__annotate__", module_annotate_get, module_annotate_set}}) {
        auto* g = new GetSet(name, mt, get, set);
        g->deletable = true;                     // the setters answer a delete themselves
        mt->attrs.set(N(name), Obj::of(g));
    }
    Ref modules = dict_new();
    interp_modules() = static_cast<Dict*>(modules.get().object());
    incref(modules.get());                       // the interpreter's own count, for the program's lifetime
    interp_modules()->flags |= GC_EXTERNAL;
    dict_set(sys->dict, Obj::of(BELLA_NAME("modules")), modules.get());
    dict_set(interp_modules(), Obj::of(BELLA_NAME("sys")), Obj::of(sys));
    dict_set(interp_modules(), Obj::of(BELLA_NAME("builtins")), Obj::of(builtins_module()));
    import_func() = dict_get(builtins_module()->dict, Obj::of(BELLA_NAME("__import__")));
    lazy_import_func() = dict_get(builtins_module()->dict, Obj::of(BELLA_NAME("__lazy_import__")));
    ClassObject* lt = types().lazy_import;
    lt->disallow_instantiation = true;           // no tp_new and no __new__ of its own: object's is what a program reads there (RL-744)
    method(lt, "__repr__", lazy_repr_m);
    method(lt, "resolve", lazy_resolve_m);
    lt->set_attr(BELLA_NAME("__doc__"), cpython_doc("type:lazy_import"));
    types().module->set_attr(BELLA_NAME("__doc__"), cpython_doc("type:module"));
}

}  // namespace bella
