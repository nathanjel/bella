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
    Ref t1, t2, t3, t4, t5, t6;
    frame.line = 4;
    t1 = rt::make_function(code_fib_annotate, f_fib_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_fib, f_fib, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_name(ns, S_fib, std::move(t2));
    frame.line = 10;
    t1 = rt::load_name(ns, M, S_range);
    t1 = rt::invoke_moving(t1.release(), {Obj::small(0), Obj::small(25)}, 0x0, true);
    t2 = rt::iter(t1.get());
    t1 = Ref{};
    for (;; BELLA_LOOK()) {
        frame.line = 10;
        t3 = rt::for_next(t2.get());
        if (rt::is_end(t3)) {
            t2 = Ref{};
            break;
        } else {
            rt::store_name(ns, S_i, std::move(t3));
            frame.line = 11;
            t3 = rt::load_name(ns, M, S_print);
            t4 = rt::load_name(ns, M, S_i);
            t5 = rt::load_name(ns, M, S_fib);
            t6 = rt::load_name(ns, M, S_i);
            t5 = rt::invoke_moving(t5.release(), {t6.release()}, 0x1, true);
            t3 = rt::invoke_moving(t3.release(), {t4.release(), t5.release()}, 0x3, true);
            t3 = Ref{};
        }
    }
    frame.line = 12;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::load_name(ns, M, S_fib);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(30)}, 0x0, true);
    t3 = rt::binary(rt::BinOp::Mul, t2.get(), Obj::small(1000));
    t2 = Ref{};
    t4 = rt::compare(rt::CmpOp::Gt, Obj::small(60), Obj::small(30));
    t1 = rt::invoke_moving(t1.release(), {K_1, t3.release(), t4.release()}, 0x6, true);
    t1 = Ref{};
    return rt::none_ref();
}

// function fib.__annotate__  (fib.py:4)
static Ref f_fib_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_fib_annotate, fn, args);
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
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_fib, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref n;
    rt::bind(fn, args, {&n});
    rt::FrameGuard frame(code_fib, M, n);
    BELLA_LOOK();
    Ref t1, t2, t3, t4;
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
    t1 = rt::invoke_moving(t1.release(), {t3.release()}, 0x1, true);
    t2 = rt::load_global(M, S_fib);
    t3 = rt::load_fast(n, "n");
    t4 = rt::binary(rt::BinOp::Sub, t3.get(), Obj::small(2));
    t3 = Ref{};
    t2 = rt::invoke_moving(t2.release(), {t4.release()}, 0x1, true);
    t3 = rt::binary(rt::BinOp::Add, t1.get(), t2.get());
    t2 = Ref{};
    t1 = Ref{};
    return std::move(t3);
}

}  // namespace bella::m_main
