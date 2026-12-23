// The thin binding of TODO task 3: the oracle's world (refmodel/oracle.py) built on
// runtime/include/bella/object.hpp, behind a C API that runtime/tests/object_differential.py loads
// with ctypes and drives in lockstep with the reference model and CPython.
//
// Operations arrive as one line of text ("set 3 x t:5", "get 0 y 1", ...); each returns its outcome
// as a Python literal, ('value', v) or ('error', 'AttributeError'), with the same normal form the
// oracle uses: tagged objects as ('T', 't5'), descriptor and hook results as the tuples the
// oracle's Python callables return. Deaths are logged in order, as the oracle logs them.
#define BELLA_CHECK_CELLS                        // a place past an object's cells, or no room in its order, is a ModelError
#include "bella/object.hpp"
#include "tags.hpp"

#include <map>
#include <memory>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

using namespace bella;

namespace {

const std::vector<std::string> NAMES = {"x", "y", "z", "s", "t", "w", "cv", "g1", "attr", "k"};
constexpr std::int64_t FUNCTION_TAGS = -(std::int64_t{1} << 40);   // a function's tag, 'f<n>': FUNCTION_TAGS - n
constexpr std::int64_t INIT_TAGS = -(std::int64_t{1} << 41);       // an __init__ of install_init's, 'i<n>': INIT_TAGS - n
constexpr std::size_t RUNTIME_CLASS = 8;
constexpr std::size_t RUNTIME_OBJECTS[] = {10, 11};

Obj marker(std::string text) {
    auto* m = new Marker(std::move(text));
    incref(m);
    return Obj::of(m);
}

std::string quote(const std::string& s) { return "'" + s + "'"; }

Function* native(std::function<Obj(std::span<const Obj>)> f) { return new Function(std::move(f)); }

struct Descriptor {
    int idx;
    ClassObject* cls;
    std::unordered_map<const Object*, Obj> store;     // the oracle's store, keyed by the object
};

struct World {
    std::vector<ClassObject*> classes;
    std::vector<Instance*> objects;                   // the program's variables: one count each
    std::map<std::string, std::unique_ptr<Site>> sites;
    std::map<std::string, std::unique_ptr<Site>> store_sites;      // one per literal-name store, apart from the reads' (C-3-105)
    std::vector<std::unique_ptr<Descriptor>> descriptors;
    std::vector<ClassObject*> made;                   // every class this world made, to dispose of
    ClassObject* tracked;
    std::vector<std::string> deaths;
    std::vector<Object*> weaks;                       // the program's weak references: one count each
    std::vector<Object*> reviver_weaks;
    std::vector<Instance*> kept;                      // what a finaliser kept
    std::unordered_map<const Object*, int> reviver_number;
    int weak_numbers = 0, revivals = 0;
    // refmodel function_classes: a function in a class (a method descriptor) and the bound method its __get__ makes
    ClassObject* function_cls = nullptr;
    ClassObject* method_cls = nullptr;
    int functions = 0;
    std::vector<std::string> init_log;                // what the __init__ functions were called with (refmodel init_log_m; C-3-106)
    std::uint64_t init_hits = 0, init_misses = 0;

    World() {
        tracked = cls({.name = "Tracked", .attrs = {{"__del__", Obj::of(tag_logger())}}});
        method_cls = cls({.name = "method", .slots = std::vector<std::string>{"__func__", "__self__"}});   // let go of in that order
        auto* func_get = native([this](std::span<const Obj> a) -> Obj {   // func_descr_get: itself for no object, else bound
            if (a[1].is_unset()) {
                incref(a[0]);
                return a[0];
            }
            Instance* m = held(new_instance(method_cls));
            setattr(m, intern("__func__"), a[0]);
            setattr(m, intern("__self__"), a[1]);
            return Obj::of(m);
        });
        function_cls = cls({.name = "function", .slots = std::vector<std::string>{},
                            .attrs = {{"__get__", Obj::of(func_get)}, {"__del__", Obj::of(tag_logger())}}});
        function_cls->method_descriptor = true;
        ClassObject* A = cls({.name = "A", .promoted = {"x", "y"}, .attrs = {{"cv", Obj::small(10)}}});
        ClassObject* B = cls({.name = "B", .bases = {A}, .promoted = {"z"}});
        ClassObject* S = cls({.name = "S", .bases = {A}, .slots = std::vector<std::string>{"s"}});
        ClassObject* T = cls({.name = "T", .slots = std::vector<std::string>{"t"}});
        ClassObject* E = cls({.name = "E", .bases = {T}, .slots = std::vector<std::string>{}});
        auto* hook = native([](std::span<const Obj> a) -> Obj {
            const auto* name = static_cast<const Str*>(a[1].object());
            if (name->text.starts_with("g")) return marker("('G', " + quote(name->text) + ")");
            throw AttributeError(name->text);
        });
        ClassObject* G = cls({.name = "G", .attrs = {{"__getattr__", Obj::of(hook)}}});
        ClassObject* X = cls({.name = "X", .dict_kind = DictKind::Plain});       // a C type's own dict slot: an ordinary dict
        ClassObject* I = cls({.name = "I", .dict_kind = DictKind::Shared});      // no values in the object: a dict of its own
        I->has_weakref = false;                                                  // nor room for a weak reference (tp_itemsize)
        classes = {A, B, S, T, E, G, X, I, runtime_class(0)};
        ClassObject* R = classes[RUNTIME_CLASS];
        for (ClassObject* c : {A, A, B, B, S, T, E, G, X, I, R, R}) objects.push_back(held(new_instance(c)));
        for (const auto& n : NAMES) sites[n] = std::make_unique<Site>();
        for (const auto& n : NAMES) store_sites[n] = std::make_unique<Site>();
        sites["<computed>"] = std::make_unique<Site>();
        ns_builtins = new DictObject();
        incref(ns_builtins);
        namespace_cells(ns_builtins, &builtins_layout);
        ns_put(ns_builtins, Obj::of(intern("abs")), marker("('B', 'abs')"));
        ns_put(ns_builtins, Obj::of(intern("len")), marker("('B', 'len')"));
        ns_put(ns_builtins, Obj::of(intern("__name__")), Obj::of(intern("builtins")));
    }

    // ---- namespaces with cells (refmodel World.op_ns_*, objects.py "A module's globals in cells"; B2) ----
    struct NameErr {};
    struct KeyErr {};
    struct RuntimeErr {};
    Layout ns_layout{{intern("a"), intern("b"), intern("c"), intern("abs"), intern("__name__")}};
    Layout builtins_layout{{}, true};
    DictObject* ns_builtins = nullptr;
    DictObject* ns_slots[2] = {nullptr, nullptr};

    static void ns_put(DictObject* d, Obj key, Obj owned) {   // a value the caller made, stored and its count given up
        dict_store(d, key, owned);
        decref(owned);
    }
    static Obj ns_key(const std::string& k) {    // "n:a" a name, "S:a" a str subclass's object, "k:7" an int
        if (k.starts_with("k:")) return Obj::small(std::stoll(k.substr(2)));
        if (k.starts_with("S:")) {
            auto* str = new Str(k.substr(2));     // immortal: a key the test makes, kept to the end
            str->flags |= HAS_ATTRIBUTES;         // not an exact str
            return Obj::of(str);
        }
        return Obj::of(intern(k.substr(2)));
    }
    std::string key_lit(Obj k) const {
        if (k.is_small()) return std::to_string(k.small_value());
        const auto* str = static_cast<const Str*>(k.object());
        return (str->flags & HAS_ATTRIBUTES) ? "('S', " + quote(str->text) + ")" : quote(str->text);
    }
    // refmodel global_load: the module's cell, the builtins' cell, else NameError; a general namespace's read is the
    // dict's lookup. Borrowed here
    Obj ns_load(DictObject* ns, std::size_t i) {
        const Str* name = ns_layout.names[i];
        Obj v = cell_get(ns, i);
        if (v.is_unset() && ns->cells->general) v = dict_find(ns, Obj::of(name));
        if (!v.is_unset()) return v;
        std::size_t j = namespace_cell_of(ns_builtins, name);
        v = cell_get(ns_builtins, j);
        if (v.is_unset() && ns_builtins->cells->general) v = dict_find(ns_builtins, Obj::of(name));
        if (v.is_unset()) throw NameErr{};
        return v;
    }
    void ns_store(DictObject* ns, std::size_t i, Obj v) {   // refmodel global_store
        if (!cell_store(ns, i, v)) dict_store(ns, Obj::of(ns_layout.names[i]), v);
    }
    void ns_delete(DictObject* ns, std::size_t i) {         // refmodel global_delete
        auto [k, v] = cell_remove(ns, i);
        if (!k.is_unset()) {
            decref(k);
            decref(v);
            return;
        }
        if (!ns->cells->general) throw NameErr{};
        Obj value = dict_pop(ns, Obj::of(ns_layout.names[i]));
        if (value.is_unset()) throw NameErr{};
        decref(value);
    }
    void ns_check() const {
        for (const DictObject* d : {ns_builtins, ns_slots[0], ns_slots[1]})
            if (d != nullptr)
                if (std::string wrong = namespace_check(d); !wrong.empty()) throw ModelError("namespace cells: " + wrong);
    }
    // a split dict (an object's, exposed or not): an entry for each value and no place of a deleted one, each under a name of the
    // class's keys (detail::close_up; what a walk by position and dict_equal rest on: RL-1245, RL-1246)
    void split_check() const {
        for (const Instance* o : objects) {
            const DictObject* d = o == nullptr ? nullptr : o->dict;
            if (d == nullptr || !d->split) continue;
            if (d->entries.size() != d->used) throw ModelError("a split dict keeps a deleted entry's place");
            for (const auto& e : d->entries)
                if (!d->split->contains(static_cast<const Str*>(e.key.object()))) throw ModelError("a split dict has a name its keys have not");
            for (std::size_t ix = 0; ix < d->entries.size(); ++ix)
                if (std::count(d->indices.begin(), d->indices.end(), static_cast<std::int64_t>(ix)) != 1)
                    throw ModelError("a split dict's entry has not one index");
        }
    }
    // refmodel module_attr_load: `module.name` at the name's site, through the cell the site keeps, else the dict's lookup
    // (a module of the module type: no data descriptor of these names), after which the site learns the name's place
    struct AttrErr {};
    std::map<std::string, std::unique_ptr<Site>> ns_sites;
    std::uint64_t ns_site_hits = 0;
    Obj ns_attr(DictObject* ns, const Str* name) {
        auto& site = ns_sites[name->text];
        if (!site) site = std::make_unique<Site>();
        if (Obj v = namespace_site_get(ns, *site); !v.is_unset()) {
            if (ns->cells->layout->names[static_cast<std::size_t>(site->module_slot)] != name)
                throw ModelError("a module site of " + name->text + " keeps another name's place");
            ++ns_site_hits;
            return v;
        }
        Obj v = dict_find(ns, Obj::of(name));
        if (v.is_unset()) throw AttrErr{};
        namespace_site_learn(ns, *site, name);
        return v;
    }
    std::string ns_op(const std::string& op, std::istringstream& in) {
        if (op == "ns_attr") {                   // slot -1: the builtins module
            long s;
            std::string name;
            in >> s >> name;
            DictObject* ns = s < 0 ? ns_builtins : ns_slots[s];
            if (ns == nullptr) return "('value', 'empty')";
            try {
                return "('value', " + lit(ns_attr(ns, intern(name))) + ")";
            } catch (const AttrErr&) {
                return "('error', 'AttributeError')";
            }
        }
        std::size_t s;
        in >> s;
        if (op == "ns_new") {                    // types.ModuleType(name).__dict__'s entries
            auto* d = new DictObject();
            incref(d);
            namespace_cells(d, &ns_layout);
            ns_put(d, Obj::of(intern("__name__")), Obj::of(intern("n" + std::to_string(s))));
            for (const char* n : {"__doc__", "__package__", "__loader__", "__spec__"}) ns_put(d, Obj::of(intern(n)), marker("None"));
            if (DictObject* old = std::exchange(ns_slots[s], d)) decref(old);
            return "('value', None)";
        }
        if (op == "ns_drop") {
            if (DictObject* old = std::exchange(ns_slots[s], nullptr)) decref(old);
            return "('value', None)";
        }
        DictObject* ns = ns_slots[s];
        if (ns == nullptr) return "('value', 'empty')";
        try {
            if (op == "ns_read") {
                std::size_t i;
                in >> i;
                return "('value', " + lit(ns_load(ns, i)) + ")";
            }
            if (op == "ns_store") {
                std::size_t i; std::string v;
                in >> i >> v;
                Ref value_ = Ref::steal(value(v));
                ns_store(ns, i, value_.get());
                return "('value', None)";
            }
            if (op == "ns_delete") {
                std::size_t i;
                in >> i;
                ns_delete(ns, i);
                return "('value', None)";
            }
            if (op == "ns_set") {
                std::string k, v;
                in >> k >> v;
                Ref value_ = Ref::steal(value(v));
                dict_store(ns, ns_key(k), value_.get());
                return "('value', None)";
            }
            if (op == "ns_del") {
                std::string k;
                in >> k;
                Obj gone = dict_pop(ns, ns_key(k));
                if (gone.is_unset()) throw KeyErr{};
                decref(gone);
                return "('value', None)";
            }
            if (op == "ns_setdefault") {
                std::string k, v;
                in >> k >> v;
                Ref value_ = Ref::steal(value(v));
                Obj key = ns_key(k);
                return "('value', " + lit(dict_setdefault(ns, key, detail::key_hash(key), value_.get())) + ")";
            }
            if (op == "ns_update") {             // RefNamespace.update_: a clean table into an empty namespace is cloned
                std::string ks, vs;
                in >> ks >> vs;
                std::vector<std::string> keys = split(ks), values = split(vs);
                std::vector<Obj> made;
                for (const auto& v : values) made.push_back(value(v));
                if (ns->used == 0) {
                    auto* other = new DictObject();
                    Ref held = Ref::share(Obj::of(other));
                    for (std::size_t k = 0; k < keys.size(); ++k) dict_store(other, ns_key(keys[k]), made[k]);
                    dict_clone_into(ns, other);
                } else {
                    for (std::size_t k = 0; k < keys.size(); ++k) dict_store(ns, ns_key(keys[k]), made[k]);
                }
                for (Obj v : made) decref(v);
                return "('value', None)";
            }
            if (op == "ns_popitem") {
                if (ns->used == 0) throw KeyErr{};
                auto [k, v] = dict_take_last(ns);
                std::string out = "('value', " + key_lit(k) + ")";
                decref(k);
                decref(v);
                return out;
            }
            if (op == "ns_clear") {
                dict_clear(ns);
                return "('value', None)";
            }
            if (op == "ns_items") {
                std::string out = "('value', (" + std::to_string(ns->used) + ", [";
                bool first = true;
                for (const auto& e : ns->entries) {
                    if (e.key.is_unset()) continue;
                    out += std::string(first ? "" : ", ") + "(" + key_lit(e.key) + ", " + lit(e.value) + ")";
                    first = false;
                }
                return out + "]))";
            }
            if (op == "ns_iter_store") {         // dictiter: the size checked at each step, deleted entries passed over
                std::size_t i; std::string v;
                in >> i >> v;
                Ref value_ = Ref::steal(value(v));
                const std::size_t used = ns->used;
                std::size_t pos = 0;
                std::string seen;
                bool first = true;
                for (;;) {
                    if (ns->used != used) throw RuntimeErr{};
                    while (pos < ns->entries.size() && ns->entries[pos].key.is_unset()) ++pos;
                    if (pos >= ns->entries.size()) break;
                    Obj k = ns->entries[pos++].key;
                    std::string shown = key_lit(k);
                    if (first) ns_store(ns, i, value_.get());
                    seen += std::string(first ? "" : ", ") + shown;
                    first = false;
                }
                return "('value', [" + seen + "])";
            }
        } catch (const NameErr&) {
            return "('error', 'NameError')";
        } catch (const KeyErr&) {
            return "('error', 'KeyError')";
        } catch (const RuntimeErr&) {
            return "('error', 'RuntimeError')";
        }
        return "('error', 'UnknownOperation')";
    }

    ~World() {
        for (DictObject*& d : ns_slots) if (DictObject* old = std::exchange(d, nullptr)) decref(old);
        decref(std::exchange(ns_builtins, nullptr));
        for (Instance* o : objects) {
            forget(o);
            decref(o);
        }
        for (auto it = kept.rbegin(); it != kept.rend(); ++it) decref(*it);
        kept.clear();
        for (Object* w : weaks) decref(w);
        for (Object* w : reviver_weaks) decref(w);
        // newest first: a subclass dies before its bases, which it holds (as CPython frees them)
        for (auto it = made.rbegin(); it != made.rend(); ++it) (*it)->dispose();
        // what the world leaves (a cycle no operation collected, a class only such a cycle holds) goes now, with its finalisers
        // logging here: the model's worlds each have a heap of their own (C-3-12: a class is counted, and its garbage holds it)
        collect_cycles();
    }

    // The oracle's tagged objects log their tag in a finaliser (Tagged.__del__, DescR.__del__; the model's has_finalizer): so
    // a collection that finalises a group a reviver keeps logs it, as CPython does
    Function* tag_logger() {
        return native([this](std::span<const Obj> a) -> Obj {
            auto* i = static_cast<Instance*>(a[0].object());
            if (tag_of(i) >= 0) deaths.push_back("'t" + std::to_string(tag_of(i)) + "'");
            else if (tag_of(i) <= INIT_TAGS) deaths.push_back("'i" + std::to_string(INIT_TAGS - tag_of(i)) + "'");
            else if (tag_of(i) <= FUNCTION_TAGS) deaths.push_back("'f" + std::to_string(FUNCTION_TAGS - tag_of(i)) + "'");
            else if (tag_of(i) <= -2) deaths.push_back("'d" + std::to_string(-tag_of(i) - 2) + "'");
            return Obj::small(0);
        });
    }

    ClassObject* cls(const ClassSpec& spec) {
        ClassObject* c = make_class(spec);
        made.push_back(c);
        return c;
    }

    static Instance* held(Instance* o) {
        incref(o);
        return o;
    }

    ClassObject* runtime_class(int variant) {
        switch (variant) {
            case 0: return cls({.name = "R0", .slots = std::vector<std::string>{"x", "k"}});
            case 1: return cls({.name = "R1", .slots = std::vector<std::string>{"x"}});
            case 2: return cls({.name = "R2", .promoted = {"y"}, .attrs = {{"x", Obj::small(7)}}});
            case 3: return cls({.name = "R3", .bases = {classes[0]}, .promoted = {"k"}});
            case 5: {                            // a metaclass's mro() puts B and A after it, none of its bases (C-3-103)
                ClassObject* c = cls({.name = "R5", .mro_hook = true});
                c->set_mro({c, classes[1], classes[0]});
                return c;
            }
            default: {
                auto* hook = native([](std::span<const Obj> a) -> Obj {
                    const auto* name = static_cast<const Str*>(a[1].object());
                    if (name->text == "x" || name->text == "k") return marker("('R4', " + quote(name->text) + ")");
                    throw AttributeError(name->text);
                });
                return cls({.name = "R4", .attrs = {{"__getattr__", Obj::of(hook)}}});
            }
        }
    }

    // ---- values ----
    // "i:42" an integer; "t:5" a fresh tagged object, held by the caller until the operation returns; "o:3" one of the program's
    // objects, a count of it held by the caller the same way
    Obj value(const std::string& v) {
        if (v.starts_with("o:")) {
            Instance* o = objects[static_cast<std::size_t>(std::stoll(v.substr(2)))];
            incref(o);
            return Obj::of(o);
        }
        if (v.starts_with("t:")) {
            Instance* t = new_instance(tracked);
            tag_of(t) = std::stoll(v.substr(2));
            incref(t);
            return Obj::of(t);
        }
        return Obj::small(std::stoll(v.substr(2)));
    }

    std::string lit(Obj v) const {
        if (v.is_small()) return std::to_string(v.small_value());
        if (v.is_unset()) return "None";
        Object* o = v.object();
        if (o->kind == Kind::Marker) return static_cast<Marker*>(o)->text;
        if (o->kind == Kind::Str) return quote(static_cast<const Str*>(o)->text);
        if (auto it = reviver_number.find(o); it != reviver_number.end()) return "('R', " + std::to_string(it->second) + ")";
        if (o->kind == Kind::Instance) {
            auto* inst = static_cast<Instance*>(o);
            if (inst->cls == method_cls)              // refmodel _norm: a bound method as its function and its object
                return "('BM', " + lit(inst->field(intern("__func__"))) + ", " + lit(inst->field(intern("__self__"))) + ")";
            std::int64_t tag = tag_of(inst);
            if (tag >= 0) return "('T', 't" + std::to_string(tag) + "')";
            if (tag <= INIT_TAGS) return "('T', 'i" + std::to_string(INIT_TAGS - tag) + "')";
            if (tag <= FUNCTION_TAGS) return "('T', 'f" + std::to_string(FUNCTION_TAGS - tag) + "')";
            if (tag <= -2) return "('T', 'd" + std::to_string(-tag - 2) + "')";
            for (std::size_t k = 0; k < objects.size(); ++k)   // refmodel _norm: one of the program's objects by its place
                if (objects[k] == o) return "('O', " + std::to_string(k) + ")";
            return "('O', 'elsewhere')";
        }
        if (o->kind == Kind::Class) {                // refmodel _norm: one of the program's classes by its place
            for (std::size_t k = 0; k < classes.size(); ++k)
                if (classes[k] == o) return "('C', " + std::to_string(k) + ")";
            return "('C', 'elsewhere')";
        }
        return "<object>";
    }
    static std::string tup(const std::vector<std::string>& items) {   // a Python tuple's repr
        std::string out = "(";
        for (std::size_t k = 0; k < items.size(); ++k) out += (k == 0 ? "" : ", ") + items[k];
        return out + (items.size() == 1 ? ",)" : ")");
    }

    // ---- descriptors ----
    Descriptor& make_descriptor(bool data) {
        auto d = std::make_unique<Descriptor>();
        d->idx = static_cast<int>(descriptors.size());
        Descriptor* dp = d.get();
        auto* get = native([dp](std::span<const Obj> a) -> Obj {
            auto it = dp->store.find(a[1].object());
            if (it != dp->store.end()) {
                incref(it->second);
                return it->second;
            }
            return marker("('DESC', " + std::to_string(dp->idx) + ")");
        });
        std::vector<std::pair<std::string, Obj>> attrs = {{"__get__", Obj::of(get)}};
        if (data) attrs.emplace_back("__set__", Obj::of(setter(dp)));
        attrs.emplace_back("__del__", Obj::of(tag_logger()));
        d->cls = cls({.name = "Desc" + std::to_string(d->idx), .attrs = attrs});
        descriptors.push_back(std::move(d));
        return *dp;
    }

    static Function* setter(Descriptor* dp) {
        return native([dp](std::span<const Obj> a) -> Obj {
            Obj v = a[2];
            incref(v);
            auto [it, fresh] = dp->store.try_emplace(a[1].object(), v);
            if (!fresh) decref(std::exchange(it->second, v));
            return Obj::small(0);
        });
    }

    // the descriptor stores forget a dropped object, in descriptor order, as the oracle does
    void forget(Instance* o) {
        for (auto& d : descriptors) {
            auto it = d->store.find(o);
            if (it != d->store.end()) {
                Obj v = it->second;
                d->store.erase(it);
                decref(v);
            }
        }
    }

    // ---- operations ----
    void drop(std::size_t i) {                        // the program drops its object; a fresh one of its class takes its place
        Instance* old = objects[i];
        forget(old);
        objects[i] = held(new_instance(old->cls));
        decref(old);
    }

    std::string exposed(std::size_t i) {                // refmodel World.op_expose: an AttributeError is the operation's
        try {
            Ref d1 = expose_dict(objects[i]);
            Ref d2 = expose_dict(objects[i]);
            std::string out = "('value', ('stable', ";
            out += d1.get() == d2.get() ? "True" : "False";
            out += ", [";
            bool first = true;
            for (auto& e : static_cast<DictObject*>(d1.get().object())->entries) {
                if (e.key.is_unset()) continue;
                out += (first ? "" : ", ") + std::string("(") + quote(static_cast<const Str*>(e.key.object())->text) + ", " + lit(e.value) + ")";
                first = false;
            }
            return out + "]))";
        } catch (const AttributeError&) {
            return "('error', 'AttributeError')";
        }
    }

    void store_tagged(std::size_t i, const std::string& name, const std::string& tagged) {
        Ref v = Ref::steal(value(tagged));            // held by the object alone once it is stored
        setattr(objects[i], intern(name), v.get(), store_sites[name].get());
    }

    template <class F>
    static std::string outcome(F&& f) {
        try {
            f();
        } catch (const AttributeError&) {
            return "('error', 'AttributeError')";
        } catch (const TypeError&) {
            return "('error', 'TypeError')";
        }
        return "('value', None)";
    }

    // refmodel World.op_ring: a cycle the program lets go of, with tags, weak references, a reviver and a holder as it says
    std::vector<std::string> split(const std::string& s) {
        std::vector<std::string> out;
        if (s == "-") return out;
        std::string part;
        std::istringstream in(s);
        while (std::getline(in, part, ',')) out.push_back(part);
        return out;
    }
    bool stored_through(Instance* m, const std::string& attr, std::vector<std::string>& outs) {
        auto found = m->cls->lookup(intern(attr));
        if (found && found->first.is_object() && found->first.object()->kind == Kind::Instance) {
            ClassObject* dc = found->first.object()->cls;
            if (dc->lookup(intern("__set__"))) {
                outs.push_back("('skipped', " + quote(attr) + ")");
                return false;
            }
        }
        return true;
    }
    // refmodel World.op_table: an ordinary dict through a run of steps, its table's slots, kind and keys after each
    std::string table(std::istringstream& in) {
        Ref held = Ref::steal(Obj::of(new DictObject()));
        auto* d = static_cast<DictObject*>(held.get().object());
        ++d->refs;                                   // made with no count: this function's
        auto hash = [](Obj k) { return detail::key_hash(k); };
        std::string out = "('value', [", what;
        for (bool first = true; in >> what; first = false) {
            std::string seen = "None", k, k2;
            if (what == "store" || what == "setdefault" || what == "del") {
                in >> k;
                Obj key = ns_key(k);
                if (what == "store") dict_store(d, key, Obj::small(1));
                else if (what == "setdefault") dict_setdefault(d, key, hash(key), Obj::small(2));
                else decref(dict_pop(d, key));
            } else if (what == "popitem") {
                if (d->used != 0) {
                    dict_unsplit(d);
                    dict_take_last(d);
                }
            } else if (what == "clear") {
                dict_clear(d);
            } else if (what == "clone") {
                if (d->used != 0 && d->entries.size() * 2 / 3 <= d->used) {
                    auto* to = new DictObject();
                    ++to->refs;
                    dict_clone_into(to, d);
                    held = Ref::steal(Obj::of(to));
                    d = to;
                }
            } else if (what == "shared") {           // a fresh object's dict, which `k` ends the sharing of
                std::size_t n, gone;
                in >> n >> gone >> k;
                d = new DictObject();
                ++d->refs;
                held = Ref::steal(Obj::of(d));
                d->split = std::make_shared<SharedKeys>();
                for (std::size_t i = 0; i < n; ++i) dict_store(d, ns_key("n:a" + std::to_string(i)), Obj::small(1));
                if (gone < n) decref(dict_pop(d, ns_key("n:a" + std::to_string(gone))));
                if (k == "popitem") {
                    dict_unsplit(d);
                    dict_take_last(d);
                } else {
                    dict_store(d, ns_key(k), Obj::small(1));
                }
            } else {                                 // walk: dictiter_iternextkey
                std::size_t step, n = 0;
                in >> step >> k >> k2;
                Obj key = ns_key(k), fresh = ns_key(k2);
                seen = "[";
                std::size_t left = d->used;
                for (std::size_t pos = 0;;) {
                    while (pos < d->entries.size() && d->entries[pos].key.is_unset()) ++pos;
                    if (pos >= d->entries.size()) break;
                    if (left-- == 0) {
                        seen += ", 'changed'";
                        break;
                    }
                    seen += (n == 0 ? "" : ", ") + key_lit(d->entries[pos++].key);
                    if (n++ == step && !dict_find(d, key).is_unset() && dict_find(d, fresh).is_unset()) {
                        decref(dict_pop(d, key));
                        dict_store(d, fresh, Obj::small(3));
                    }
                }
                seen += "]";
            }
            out += std::string(first ? "" : ", ") + "('" + what + "', " + seen + ", " + std::to_string(d->indices.size()) + ", " + (d->general ? "True" : "False") + ", [";
            bool one = true;
            for (const auto& e : d->entries)
                if (!e.key.is_unset()) {
                    out += (one ? "" : ", ") + key_lit(e.key);
                    one = false;
                }
            out += "])";
        }
        return out + "])";
    }

    std::string ring(std::istringstream& in) {
        std::string classes_s, name, extra, tags_s, weaks_s, reviver, hold_s;
        in >> classes_s >> name >> extra >> tags_s >> weaks_s >> reviver >> hold_s;
        std::vector<Instance*> ms;
        for (const auto& c : split(classes_s)) ms.push_back(held(new_instance(classes[static_cast<std::size_t>(std::stoll(c))])));
        std::size_t n = ms.size();
        std::vector<std::string> outs;
        for (std::size_t k = 0; k < n; ++k)
            if (stored_through(ms[k], name, outs)) outs.push_back(outcome([&] { setattr(ms[k], intern(name), Obj::of(ms[(k + 1) % n])); }));
        auto tags = split(tags_s);
        for (std::size_t k = 0; k < tags.size(); ++k) {
            if (!stored_through(ms[k], extra, outs)) continue;
            Ref v = Ref::steal(value("t:" + tags[k]));
            outs.push_back(outcome([&] { setattr(ms[k], intern(extra), v.get()); }));
        }
        auto kinds = split(weaks_s);
        for (std::size_t k = 0; k < kinds.size(); ++k) {
            if (kinds[k] == "N") continue;
            int number = weak_numbers++;             // the oracle numbers it before it is made, or refused
            outs.push_back(outcome([&] {
                if (!ms[k]->cls->has_weakref) throw TypeError("cannot create weak reference");
                if (kinds[k] == "F") {
                    if (Object* shared = weak_basic(ms[k], WeakKind::BasicRef)) {
                        incref(shared);
                        this->weaks.push_back(shared);
                        return;
                    }
                    Object* holder = marker("weak").object();
                    weak_link(holder, ms[k], Obj{}, WeakKind::BasicRef);
                    this->weaks.push_back(holder);
                    return;
                }
                auto* callback = native([this, number](std::span<const Obj> a) -> Obj {
                    bool dead = weak_record(a[0].object())->target == nullptr;
                    deaths.push_back("('cb', " + std::to_string(number) + ", " + (dead ? "True" : "False") + ")");
                    return Obj::small(0);
                });
                Object* holder = marker("weak").object();
                weak_link(holder, ms[k], Obj::of(callback), WeakKind::Other);
                this->weaks.push_back(holder);
            }));
        }
        if (reviver != "-") {
            int number = revivals++;
            auto* fin = native([this, number](std::span<const Obj> a) -> Obj {
                deaths.push_back("('fin', " + std::to_string(number) + ")");
                auto* o = static_cast<Instance*>(a[0].object());
                incref(o);
                kept.push_back(o);
                return Obj::small(0);
            });
            ClassObject* c = cls({.name = "Reviver", .slots = std::vector<std::string>{"value", "__weakref__"}, .attrs = {{"__del__", Obj::of(fin)}}});
            Instance* vm = new_instance(c);
            reviver_number[vm] = number;
            Ref hold = Ref::share(Obj::of(vm));
            setattr(vm, intern("value"), Obj::of(ms[1 % n]));
            Object* holder = marker("weak").object();
            weak_link(holder, vm, Obj{}, WeakKind::BasicRef);
            reviver_weaks.push_back(holder);
            if (stored_through(ms[0], reviver, outs)) outs.push_back(outcome([&] { setattr(ms[0], intern(reviver), hold.get()); }));
        }
        bool held_there = false;
        if (hold_s != "-") {
            Instance* h = objects[static_cast<std::size_t>(std::stoll(hold_s))];
            const std::uint32_t before = ms[0]->refs;
            outs.push_back(outcome([&] { setattr(h, intern(name), Obj::of(ms[0])); }));
            held_there = ms[0]->refs == before + 1;   // a store that failed, or put it nowhere, holds nothing
        }
        for (auto it = ms.rbegin(); it != ms.rend(); ++it) {   // CPython lets go of its list last to first
            if (held_there && *it == ms[0]) release_held(*it);
            else decref(*it);
        }
        std::string out = "('value', [";
        for (std::size_t i = 0; i < outs.size(); ++i) out += (i ? ", " : "") + outs[i];
        return out + "])";
    }

    // refmodel World.op_call: `o.name()`, the method form (load_method) and a call of what it found; the object is let go of,
    // then the callable (a bound method a class with __getattr__ gave dies there)
    std::string call(std::size_t i, const std::string& name) {
        MethodLoad how = MethodLoad::Generic;
        Ref fn = load_method(objects[i], intern(name), sites[name].get(), how);
        Ref owner = how == MethodLoad::Method ? Ref::share(Obj::of(objects[i])) : Ref{};
        std::string out = "('value', " + called(fn.get(), owner.get()) + ")";
        owner = Ref{};
        return out;
    }
    // refmodel World._call_m: a function says which it is and what it was given, a bound method calls its function with its
    // object first; nothing else of the world's is callable
    std::string called(Obj fn, Obj self) const {
        if (fn.is_object() && fn.object()->kind == Kind::Instance) {
            auto* f = static_cast<Instance*>(fn.object());
            if (f->cls == function_cls)
                return "('M', 'f" + std::to_string(FUNCTION_TAGS - tag_of(f)) + "', (" + (self.is_unset() ? "" : lit(self) + ",") + "))";
            if (f->cls == method_cls) return called(f->field(intern("__func__")), f->field(intern("__self__")));
        }
        throw TypeError("not callable");
    }

    // refmodel World._call_m with arguments: an __init__ of install_init's says it ran and gives None (Unset here); another
    // function says which it is and what it was given; a bound method calls its function with its object first; nothing else
    // is callable. A new reference, or Unset for None
    Obj call_model(Obj fn, const std::vector<Obj>& args) {
        if (fn.is_object() && fn.object()->kind == Kind::Instance) {
            auto* f = static_cast<Instance*>(fn.object());
            if (f->cls == function_cls) {
                std::vector<std::string> shown;
                for (Obj a : args) shown.push_back(lit(a));
                if (tag_of(f) <= INIT_TAGS) {
                    init_log.push_back("('I', 'i" + std::to_string(INIT_TAGS - tag_of(f)) + "', " + tup(shown) + ")");
                    return Obj{};
                }
                return marker("('M', 'f" + std::to_string(FUNCTION_TAGS - tag_of(f)) + "', " + tup(shown) + ")");
            }
            if (f->cls == method_cls) {
                std::vector<Obj> with{f->field(intern("__self__"))};
                with.insert(with.end(), args.begin(), args.end());
                return call_model(f->field(intern("__func__")), with);
            }
        }
        throw TypeError("not callable");
    }
    // refmodel Runtime.call_class, the class's calls through its __init__ entry (C-3-106): the outcome of `C(v)`, the object
    // made let go of at once
    std::string construct(ClassObject* c, std::int64_t v) {
        static const Str* const init_name = intern("__init__");
        static const Str* const new_name = intern("__new__");
        Ref made;
        if (Obj init = init_entry_use(c, nullptr, [] { return true; }); !init.is_unset()) {
            ++init_hits;
            made = Ref::steal(Obj::of(held(new_instance(c))));
            init_tail(made, init, v);
        } else {
            ++init_misses;
            if (auto n = c->lookup(new_name)) {      // slot_tp_new: the function the class's attribute gives, called with the class
                Ref keep = Ref::share(n->first);
                made = Ref::steal(call_model(n->first, {Obj::of(c), Obj::small(v)}));
                return "('value', " + lit(made.get()) + ")";
            }
            auto found = c->lookup(init_name);
            if (!found) throw TypeError("takes no arguments");
            made = Ref::steal(Obj::of(held(new_instance(c))));
            Obj f = found->first;
            if (f.is_object() && f.object()->kind == Kind::Instance && f.object()->cls->method_descriptor) {
                init_tail(made, f, v);
            } else {                                 // lookup_maybe_method: bound by its type's __get__, then called alone
                Ref hold = Ref::share(f);
                auto get = f.is_object() && f.object()->cls != nullptr ? f.object()->cls->lookup(intern("__get__")) : std::nullopt;
                Ref bound;
                if (get) {
                    bound = Ref::steal(static_cast<Function*>(get->first.object())->fn(std::vector<Obj>{f, made.get(), Obj::of(c)}));
                    hold = Ref{};                    // let go of once bound
                } else {
                    bound = Ref::share(f);
                }
                Ref result = Ref::steal(call_model(bound.get(), {Obj::small(v)}));
                bound = Ref{};
                hold = Ref{};
                if (!result.get().is_unset()) throw TypeError("__init__() should return None");
            }
        }
        return "('value', " + lit(made.get()) + ")";
    }
    // refmodel _init_tail: the function held for the call and let go of before the result is asked
    void init_tail(Ref& made, Obj init, std::int64_t v) {
        Ref hold = Ref::share(init);
        Ref result = Ref::steal(call_model(init, {made.get(), Obj::small(v)}));
        hold = Ref{};
        if (!result.get().is_unset()) {
            result = Ref{};
            throw TypeError("__init__() should return None");
        }
    }

    std::string get(std::size_t i, const std::string& name, bool computed) {
        Ref r = getattr(objects[i], intern(name), sites[computed ? "<computed>" : name].get());
        return "('value', " + lit(r.get()) + ")";
    }

    std::string apply(const std::string& line) {
        std::istringstream in(line);
        std::string op;
        in >> op;
        try {
            if (op == "get") {
                std::size_t i; std::string name; int computed;
                in >> i >> name >> computed;
                return get(i, name, computed != 0);
            }
            if (op == "optget") {                // getattr with a default (RL-1082)
                std::size_t i; std::string name;
                in >> i >> name;
                Ref r = optional_getattr(objects[i], intern(name));
                return r.get().is_unset() ? std::string("('value', '<absent>')") : "('value', " + lit(r.get()) + ")";
            }
            if (op == "set") {
                std::size_t i; std::string name, v;
                in >> i >> name >> v;
                Ref temp = Ref::steal(value(v));
                setattr(objects[i], intern(name), temp.get(), store_sites[name].get());
                return "('value', None)";
            }
            if (op == "store_run") {             // one name stored several times at its site (refmodel World.op_store_run)
                std::size_t i; std::string name, values;
                in >> i >> name >> values;
                std::string out = "('value', [";
                bool first = true;
                for (const std::string& v : split(values)) {
                    Ref temp = Ref::steal(value("i:" + v));
                    out += (first ? "" : ", ") + outcome([&] { setattr(objects[i], intern(name), temp.get(), store_sites[name].get()); });
                    first = false;
                }
                return out + "])";
            }
            if (op == "del") {
                std::size_t i; std::string name;
                in >> i >> name;
                delattr(objects[i], intern(name));
                return "('value', None)";
            }
            if (op == "table") return table(in);
            if (op == "attribute_run") {            // refmodel World.op_attribute_run (C-9-18)
                std::size_t i; int fill; std::string then, name, v;
                in >> i >> fill >> then;
                for (int k = 0; k <= fill; ++k) drop(i);
                std::string out = "('value', [";
                bool first = true;
                while (in >> name >> v) {
                    out += (first ? "" : ", ") + (name == "=" ? exposed(i) : outcome([&] {
                        if (v == "-") delattr(objects[i], intern(name));
                        else store_tagged(i, name, v);
                    }));
                    first = false;
                }
                if (then == "expose") out += ", " + exposed(i);
                if (then != "leave") drop(i);
                return out + "])";
            }
            if (op == "expose") {
                std::size_t i;
                in >> i;
                return exposed(i);
            }
            if (op == "del_dict") {              // the del, the first thing asked after it, and the probe (refmodel World.op_del_dict)
                std::size_t i; std::string then, name, v, n1, v1, n2, v2;
                in >> i >> then >> name >> v >> n1 >> v1 >> n2 >> v2;
                Ref temp = Ref::steal(value(v));
                del_dict(objects[i]);
                std::string first = "('value', None)";
                try {
                    if (then == "get") first = get(i, name, false);
                    else if (then == "call") first = call(i, name);
                    else if (then == "set") setattr(objects[i], intern(name), temp.get());
                    else if (then == "del") delattr(objects[i], intern(name));
                    else if (then == "expose") {
                        Ref d = expose_dict(objects[i]);
                        first = "('value', " + std::to_string(static_cast<DictObject*>(d.get().object())->used) + ")";
                    }
                } catch (const AttributeError&) {
                    first = "('error', 'AttributeError')";
                } catch (const TypeError&) {
                    first = "('error', 'TypeError')";
                }
                if (n1 != "-") {
                    for (const auto& [n, tagged] : {std::pair{n1, v1}, std::pair{n2, v2}}) {
                        Ref held = Ref::steal(value(tagged));
                        setattr(objects[i], intern(n), held.get());
                    }
                    del_dict(objects[i]);
                }
                return "('value', " + first + ")";
            }
            if (op == "replace_dict") {
                std::size_t i; long src;
                in >> i >> src;
                if (src < 0) {
                    set_dict(objects[i], new DictObject());
                } else {
                    Ref d = expose_dict(objects[static_cast<std::size_t>(src)]);
                    set_dict(objects[i], static_cast<DictObject*>(d.get().object()));
                }
                return "('value', None)";
            }
            if (op == "set_class_attr") {
                std::size_t ci; std::string name, v;
                in >> ci >> name >> v;
                Ref temp = Ref::steal(value(v));
                classes[ci]->set_attr(intern(name), temp.get());
                return "('value', None)";
            }
            if (op == "del_class_attr") {
                std::size_t ci; std::string name;
                in >> ci >> name;
                classes[ci]->del_attr(intern(name));
                return "('value', None)";
            }
            if (op == "finaliser") {                // refmodel World.op_finaliser (C-9-17)
                std::size_t ci, i; std::string kind, name, v;
                in >> ci >> kind >> i >> name >> v;
                drop(i);
                std::string out = "('value', (" + outcome([&] {
                    if (kind == "take") return classes[ci]->del_attr(intern("__del__"));
                    classes[ci]->set_attr(intern("__del__"), Obj::of(native([this, ci](std::span<const Obj>) -> Obj {
                        deaths.push_back("('gone', " + std::to_string(ci) + ")");
                        return Obj::small(0);
                    })));
                }) + ", ";
                out += outcome([&] { store_tagged(i, name, v); }) + "))";
                drop(i);
                return out;
            }
            if (op == "install_method") {           // refmodel World.op_install_method
                std::size_t ci; std::string name;
                in >> ci >> name;
                Instance* fn = new_instance(function_cls);
                tag_of(fn) = FUNCTION_TAGS - ++functions;
                Ref temp = Ref::share(Obj::of(fn));       // the caller's reference until the operation returns
                classes[ci]->set_attr(intern(name), temp.get());
                return "('value', None)";
            }
            if (op == "call") {
                std::size_t i; std::string name;
                in >> i >> name;
                return call(i, name);
            }
            if (op == "install_init") {             // refmodel World.op_install_init (C-3-106)
                std::size_t ci; std::string kind;
                in >> ci >> kind;
                if (kind == "delete") {
                    classes[ci]->del_attr(intern("__init__"));
                    return "('value', None)";
                }
                Instance* fn;
                if (kind == "data" || kind == "nondata") {
                    Descriptor& d = make_descriptor(kind == "data");
                    fn = new_instance(d.cls);
                    tag_of(fn) = -2 - d.idx;
                } else {
                    fn = new_instance(function_cls);
                    ++functions;
                    tag_of(fn) = (kind == "init" ? INIT_TAGS : FUNCTION_TAGS) - functions;
                }
                Ref temp = Ref::share(Obj::of(fn));       // the caller's reference until the operation returns
                classes[ci]->set_attr(intern("__init__"), temp.get());
                return "('value', None)";
            }
            if (op == "install_new") {              // refmodel World.op_install_new
                std::size_t ci;
                in >> ci;
                Instance* fn = new_instance(function_cls);
                tag_of(fn) = FUNCTION_TAGS - ++functions;
                Ref temp = Ref::share(Obj::of(fn));
                classes[ci]->set_attr(intern("__new__"), temp.get());
                return "('value', None)";
            }
            if (op == "construct") {                // refmodel World.op_construct: the calls, then what the __init__s were given
                std::size_t ci; std::string vs;
                in >> ci >> vs;
                std::vector<std::string> outs;
                for (const std::string& v : split(vs)) {
                    std::string out;
                    try {
                        out = construct(classes[ci], std::stoll(v));
                    } catch (const TypeError&) {
                        out = "('error', 'TypeError')";
                    }
                    outs.push_back(out);
                }
                std::string log = tup(init_log);
                init_log.clear();
                return "('value', (" + tup(outs) + ", " + log + "))";
            }
            if (op == "install_descriptor") {
                std::size_t ci; std::string name; int data;
                in >> ci >> name >> data;
                Descriptor& d = make_descriptor(data != 0);
                Instance* desc = new_instance(d.cls);
                tag_of(desc) = -2 - d.idx;
                Ref temp = Ref::share(Obj::of(desc));       // the caller's reference until the operation returns
                classes[ci]->set_attr(intern(name), temp.get());
                return "('value', None)";
            }
            if (op == "promote_descriptor") {
                std::size_t di;
                in >> di;
                Descriptor* d = descriptors[di].get();
                d->cls->set_attr(intern("__set__"), Obj::of(setter(d)));
                return "('value', None)";
            }
            if (op == "demote_descriptor") {
                std::size_t di;
                in >> di;
                descriptors[di]->cls->del_attr(intern("__set__"));
                return "('value', None)";
            }
            if (op == "drop") {
                std::size_t i;
                in >> i;
                drop(i);
                return "('value', None)";
            }
            if (op == "churn") {                 // dropped and replaced that many times (refmodel World.op_churn)
                std::size_t i; int times;
                in >> i >> times;
                for (int k = 0; k < times; ++k) drop(i);
                return "('value', None)";
            }
            if (op == "probe") {                 // fresh instances asked which dict they have (refmodel World.op_probe)
                std::size_t i; int delete_first; std::string n1, n2, t1, t2, t3, t4;
                in >> i >> delete_first >> n1 >> n2 >> t1 >> t2 >> t3 >> t4;
                drop(i);
                std::string out = "('value', [";
                if (delete_first) out += outcome([&] { delattr(objects[i], intern(n2)); }) + ", ";
                out += outcome([&] { store_tagged(i, n1, t1); store_tagged(i, n2, t2); }) + ", ";
                drop(i);
                out += outcome([&] { store_tagged(i, n2, t3); store_tagged(i, n1, t4); });
                drop(i);
                return out + "])";
            }
            if (op == "weak_new") {
                std::size_t i; std::string with;
                in >> i >> with;
                Object* target = objects[i];
                int number = weak_numbers++;
                if (!objects[i]->cls->has_weakref) throw TypeError("cannot create weak reference");
                if (with == "False") {
                    if (Object* shared = weak_basic(target, WeakKind::BasicRef)) {
                        std::size_t at = static_cast<std::size_t>(std::find(weaks.begin(), weaks.end(), shared) - weaks.begin());
                        return "('value', " + std::to_string(at) + ")";
                    }
                    Object* holder = marker("weak").object();
                    weak_link(holder, target, Obj{}, WeakKind::BasicRef);
                    weaks.push_back(holder);
                    return "('value', -1)";
                }
                auto* callback = native([this, number](std::span<const Obj> a) -> Obj {
                    bool dead = weak_record(a[0].object())->target == nullptr;
                    deaths.push_back("('cb', " + std::to_string(number) + ", " + (dead ? "True" : "False") + ")");
                    return Obj::small(0);
                });
                Object* holder = marker("weak").object();
                weak_link(holder, target, Obj::of(callback), WeakKind::Other);
                weaks.push_back(holder);
                return "('value', -1)";
            }
            if (op == "weak_call") {
                std::size_t i;
                in >> i;
                if (i >= weaks.size()) return "('value', None)";
                Object* target = weak_record(weaks[i])->target;
                if (target == nullptr) return "('value', 'dead')";
                for (std::size_t k = 0; k < objects.size(); ++k)
                    if (objects[k] == target) return "('value', " + std::to_string(k) + ")";
                return "('value', 'elsewhere')";
            }
            if (op == "weak_drop") {
                std::size_t i;
                in >> i;
                if (i >= weaks.size()) return "('value', None)";
                Object* w = weaks[i];
                weaks.erase(weaks.begin() + static_cast<std::ptrdiff_t>(i));
                decref(w);
                return "('value', None)";
            }
            if (op == "revive") {
                std::size_t i; std::string name, v;
                in >> i >> name >> v;
                int number = revivals++;
                auto* fin = native([this, number](std::span<const Obj> a) -> Obj {
                    deaths.push_back("('fin', " + std::to_string(number) + ")");
                    auto* o = static_cast<Instance*>(a[0].object());
                    incref(o);
                    kept.push_back(o);
                    return Obj::small(0);
                });
                ClassObject* c = cls({.name = "Reviver", .slots = std::vector<std::string>{"value", "__weakref__"}, .attrs = {{"__del__", Obj::of(fin)}}});
                Instance* vm = new_instance(c);
                reviver_number[vm] = number;
                Ref hold = Ref::share(Obj::of(vm));
                Ref held = Ref::steal(value(v));
                setattr(vm, intern("value"), held.get());
                held = Ref{};
                Object* holder = marker("weak").object();
                weak_link(holder, vm, Obj{}, WeakKind::BasicRef);
                reviver_weaks.push_back(holder);
                setattr(objects[i], intern(name), hold.get());
                return "('value', None)";
            }
            if (op == "collect") {                   // refmodel World.op_collect: a full collection whatever the generation
                int generation;
                in >> generation;
                collect_cycles();
                return "('value', None)";
            }
            if (op == "ring") return ring(in);
            if (op == "release_kept") {
                std::vector<Instance*> going = std::move(kept);
                kept.clear();
                for (auto it = going.rbegin(); it != going.rend(); ++it) decref(*it);
                std::string out = "('value', [";
                bool first = true;
                for (Object* w : reviver_weaks) {
                    out += std::string(first ? "" : ", ") + (weak_record(w)->target == nullptr ? "True" : "False");
                    first = false;
                }
                return out + "])";
            }
            if (op == "recreate_class") {
                int variant;
                in >> variant;
                ClassObject* old = classes.back();
                for (std::size_t k = 0; k < std::size(RUNTIME_OBJECTS); ++k) {
                    Instance* o = objects.back();
                    objects.pop_back();
                    forget(o);
                    decref(o);
                }
                for (auto& [name, value] : old->attrs.items()) old->del_attr(name);   // both sides let go of them now
                old->dispose();
                std::erase(made, old);
                classes.pop_back();
                ClassObject* fresh = runtime_class(variant);
                classes.push_back(fresh);
                for (std::size_t k = 0; k < std::size(RUNTIME_OBJECTS); ++k) objects.push_back(held(new_instance(fresh)));
                return "('value', " + quote(fresh->name) + ")";
            }
            if (op.starts_with("ns_")) {
                std::string out = ns_op(op, in);
                ns_check();
                split_check();
                return out;
            }
            return "('error', 'UnknownOperation')";
        } catch (const AttributeError&) {
            return "('error', 'AttributeError')";
        } catch (const TypeError&) {
            return "('error', 'TypeError')";
        }
    }

    std::string sweep() {
        std::string out = "[";
        bool first = true;
        for (std::size_t i = 0; i < objects.size(); ++i)
            for (const auto& n : NAMES) {
                std::string r;
                try {
                    Ref v = getattr(objects[i], intern(n), sites[n].get());
                    r = "('value', " + lit(v.get()) + ")";
                } catch (const AttributeError&) {
                    r = "('error', 'AttributeError')";
                }
                out += (first ? "" : ", ") + r;
                first = false;
            }
        return out + "]";
    }
};

World* current = nullptr;
thread_local std::string result;

const char* answer(std::string s) {
    result = std::move(s);
    return result.c_str();
}

}  // namespace

extern "C" {

void* bw_new(int checking) {
    heap().checking = checking != 0;
    heap().quarantine = checking != 0;
    if (checking != 0) type_cache.fill({});      // what an unchecked world left would be hit with no comparison
    auto* w = new World();
    current = w;
    heap().on_death = [](Object* o) { untag(o); };   // the tags are logged by their classes' finalisers (World::tag_logger)
    return w;
}

void bw_free(void* w) {
    current = static_cast<World*>(w);
    delete static_cast<World*>(w);
    current = nullptr;
    empty_graveyard();
}

const char* bw_apply(void* w, const char* line) {
    auto* world = static_cast<World*>(w);
    current = world;
    try {
        return answer(world->apply(line));
    } catch (const ModelError& e) {
        return answer(std::string("MODEL ERROR: ") + e.what());
    }
}

const char* bw_sweep(void* w) {
    auto* world = static_cast<World*>(w);
    current = world;
    try {
        return answer(world->sweep());
    } catch (const ModelError& e) {
        return answer(std::string("MODEL ERROR: ") + e.what());
    }
}

const char* bw_deaths(void* w) {
    auto* world = static_cast<World*>(w);
    std::string out = "[";
    for (std::size_t i = 0; i < world->deaths.size(); ++i) out += (i ? ", " : "") + world->deaths[i];
    world->deaths.clear();
    return answer(out + "]");
}

unsigned long long bw_hits(void* w) {
    unsigned long long n = 0;
    for (auto& [k, s] : static_cast<World*>(w)->sites) n += s->hits;
    return n;
}

unsigned long long bw_init_hits(void* w) { return static_cast<World*>(w)->init_hits; }

unsigned long long bw_store_hits(void* w) {
    unsigned long long n = 0;
    for (auto& [k, s] : static_cast<World*>(w)->store_sites) n += s->hits;
    return n;
}

}  // extern "C"
