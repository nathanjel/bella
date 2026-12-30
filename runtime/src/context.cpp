// Python/context.c on the prelude's Context fields. The private module still
// owns the single thread's _current and the shared copy-on-write _Vars.
#include "bella/runtime.hpp"

namespace bella {
namespace {
Module* globals;                                 // the immortal prelude namespace

Ref copy_context(Obj, Args a) {
    if (a.npos || a.nkw) noargs(a, "_contextvars.copy_context");
    Ref current = load_global(globals, BELLA_NAME("_current"));
    if (current.get() == None())                 // context_get makes the initial empty context lazily
        current = invoke(load_global(globals, BELLA_NAME("_get")).get(), {});

    Ref vars = state_get(current.get(), BELLA_NAME("_vars"));
    Ref copy = own(allocate_instance(type_of(current.get())));
    state_set(copy.get(), BELLA_NAME("_vars"), vars.get());
    state_set(copy.get(), BELLA_NAME("_prev"), None());
    state_set(copy.get(), BELLA_NAME("_entered"), boolean(false));
    return copy;
}

// _PyContext_Exit. Only run can enter or leave a context here. Each store
// replaces an existing private field, and the caller still owns self.
struct LeaveContext {
    Obj self;
    ~LeaveContext() {
        store_global(globals, BELLA_NAME("_current"), state_get(self, BELLA_NAME("_prev")));
        state_set(self, BELLA_NAME("_prev"), None());
        state_set(self, BELLA_NAME("_entered"), boolean(false));
    }
};

Ref context_run(Obj self, Args a) {
    if (!a.npos) raise_new("TypeError", "run() missing 1 required positional argument");
    if (is_true_obj(state_get(self, BELLA_NAME("_entered")).get()))
        raise_new("RuntimeError", "cannot enter context: " + name_arg(repr_of(self).get())->text + " is already entered");

    state_set(self, BELLA_NAME("_entered"), boolean(true));
    state_set(self, BELLA_NAME("_prev"), dict_get(globals->dict, Obj::of(BELLA_NAME("_current"))));
    store_global(globals, BELLA_NAME("_current"), Ref::share(self));
    LeaveContext restore{self};
    // Vectorcall borrows the tail, including keyword values. A starred outer
    // call's tuple includes the callable and cannot be passed on as this tail.
    return invoke(a.pos(0), Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
}
}  // namespace

void put_context_methods(Module* ns) {
    globals = ns;
    Ref copy = own(new Builtin("copy_context", copy_context));
    dict_set(ns->dict, Obj::of(BELLA_NAME("copy_context")), copy.get());
    auto* context = static_cast<ClassObject*>(dict_get(ns->dict, Obj::of(BELLA_NAME("Context"))).object());
    auto* run = new Builtin("run", context_run, Obj{}, Binding::Method);
    run->owner = context;
    Ref held = own(run);
    context->set_attr(BELLA_NAME("run"), held.get());
}
}  // namespace bella
