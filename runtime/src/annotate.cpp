// The globals of a compiler-generated annotationlib re-run (C-3-65, A220). Its private unit supplies
// the evaluator's helpers. Only its Python frame runs over the substitute globals, as a function
// reconstructed by types.FunctionType would. As in _PyEval_BuiltinsFromGlobals, the lookup bypasses
// __missing__ and the default builtins do not insert a key into the mapping.
#include "bella/runtime.hpp"

namespace bella {
Ref annotate_frame(Obj globals) {
    if (!is_dict(globals)) raise_new("TypeError", "globals must be a dict");
    auto* g = static_cast<Dict*>(globals.object());
    Obj given = dict_get(g, Obj::of(BELLA_NAME("__builtins__")));
    Dict* builtins = builtins_module()->dict;
    if (is_kind(given, Kind::Module)) builtins = static_cast<Module*>(given.object())->dict;
    else if (is_dict(given)) builtins = static_cast<Dict*>(given.object());
    else if (!given.is_unset()) throw NotImplemented("annotationlib: __builtins__ that is not a module or dict");
    return own(new Module(g, builtins));
}
}  // namespace bella
