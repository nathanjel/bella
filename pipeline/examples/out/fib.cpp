// fib.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* const S_fib = rt::intern("fib");
static const rt::Str* const S_i = rt::intern("i");
static const rt::Str* const S_int = rt::intern("int");
static const rt::Str* const S_print = rt::intern("print");
static const rt::Str* const S_range = rt::intern("range");
static Obj K_1, K_2, K_3;

static const rt::Code code_module{"<module>", "<module>", "fib.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_fib_annotate{"__annotate__", "fib.__annotate__", "fib.py", 4, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_fib{"fib", "fib", "fib.py", 4, 1, 0, 0, false, false, {"n"}, nullptr, true, {}, {}, 3, false, {0}};

static Ref f_fib_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_fib(rt::PyFunction* fn, rt::Args args);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    K_1 = Obj::of(rt::intern("fib(60) fits the 63-bit immediate:"));
    K_2 = Obj::of(rt::intern("n"));
    K_3 = Obj::of(rt::intern("return"));
}

// the module body of fib.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9;
    frame.line = 4;
    t1 = rt::make_function(code_fib_annotate, f_fib_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_fib, f_fib, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_name(ns, S_fib, std::move(t2));
    frame.line = 10;
    t1 = rt::load_name(ns, M, S_range);
    t2 = rt::invoke(t1.get(), {Obj::small(0), Obj::small(25)});
    t1 = Ref{};
    t3 = rt::iter(t2.get());
    t2 = Ref{};
    for (;; BELLA_LOOK()) {
        frame.line = 10;
        t4 = rt::for_next(t3.get());
        if (rt::is_end(t4)) {
            t3 = Ref{};
            break;
        } else {
            rt::store_name(ns, S_i, std::move(t4));
            frame.line = 11;
            t4 = rt::load_name(ns, M, S_print);
            t5 = rt::load_name(ns, M, S_i);
            t6 = rt::load_name(ns, M, S_fib);
            t7 = rt::load_name(ns, M, S_i);
            t8 = rt::invoke(t6.get(), {t7.get()});
            t7 = Ref{};
            t6 = Ref{};
            t9 = rt::invoke(t4.get(), {t5.get(), t8.get()});
            t8 = Ref{};
            t5 = Ref{};
            t4 = Ref{};
            t9 = Ref{};
        }
    }
    frame.line = 12;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::load_name(ns, M, S_fib);
    t3 = rt::invoke(t2.get(), {Obj::small(30)});
    t2 = Ref{};
    t4 = rt::binary(rt::BinOp::Mul, t3.get(), Obj::small(1000));
    t3 = Ref{};
    t5 = rt::compare(rt::CmpOp::Gt, Obj::small(60), Obj::small(30));
    t6 = rt::invoke(t1.get(), {K_1, t4.get(), t5.get()});
    t5 = Ref{};
    t4 = Ref{};
    t1 = Ref{};
    t6 = Ref{};
    return rt::none_ref();
}

// function fib.__annotate__  (fib.py:4)
static Ref f_fib_annotate(rt::PyFunction* fn, rt::Args args) {
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format0;
    Ref _ann1;
    rt::bind(fn, args, {&_format0});
    rt::FrameGuard frame(code_fib_annotate, M, _format0, _ann1);
    rt::StackValues stack_values(_ann1, _format0);
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 4;
    t1 = rt::load_fast(_format0, "_format0");
    t2 = rt::compare(rt::CmpOp::Gt, t1.get(), Obj::small(2));
    t1 = Ref{};
    t3 = rt::truth_ref(t2.get());
    t2 = Ref{};
    if (rt::test(t3)) {
        t1 = rt::builtin("NotImplementedError");
        rt::raise_type(t1.get(), Obj{}, false);
    }
    t1 = rt::build_map({}, {});
    _ann1 = std::move(t1);
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_2, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_3, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function fib  (fib.py:4)
static Ref f_fib(rt::PyFunction* fn, rt::Args args) {
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref n;
    rt::bind(fn, args, {&n});
    rt::FrameGuard frame(code_fib, M, n);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9;
    frame.line = 5;
    t1 = rt::load_fast(n, "n");
    t2 = rt::compare(rt::CmpOp::Lt, t1.get(), Obj::small(2));
    t1 = Ref{};
    t3 = rt::truth_ref(t2.get());
    t2 = Ref{};
    if (rt::test(t3)) {
        frame.line = 6;
        t1 = rt::load_fast(n, "n");
        return std::move(t1);
    }
    frame.line = 7;
    t1 = rt::load_global(M, S_fib);
    t2 = rt::load_fast(n, "n");
    t3 = rt::binary(rt::BinOp::Sub, t2.get(), Obj::small(1));
    t2 = Ref{};
    t4 = rt::invoke(t1.get(), {t3.get()});
    t3 = Ref{};
    t1 = Ref{};
    t5 = rt::load_global(M, S_fib);
    t6 = rt::load_fast(n, "n");
    t7 = rt::binary(rt::BinOp::Sub, t6.get(), Obj::small(2));
    t6 = Ref{};
    t8 = rt::invoke(t5.get(), {t7.get()});
    t7 = Ref{};
    t5 = Ref{};
    t9 = rt::binary(rt::BinOp::Add, t4.get(), t8.get());
    t8 = Ref{};
    t4 = Ref{};
    return std::move(t9);
}

}  // namespace bella::m_main
