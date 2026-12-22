// fact_big.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* S_factorial = nullptr;
static const rt::Str* S_int = nullptr;
static const rt::Str* S_print = nullptr;
static const rt::Str* S_range = nullptr;
static Obj K_1, K_2;
static rt::Layout* GLOBALS = nullptr;   // the module's globals, a cell each (made once, lives to the end)

static const rt::Code code_module{"<module>", "<module>", "fact_big.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_factorial_annotate{"__annotate__", "factorial.__annotate__", "fact_big.py", 4, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_factorial{"factorial", "factorial", "fact_big.py", 4, 1, 0, 0, false, false, {"n", "result", "i"}, nullptr, true, {}, {}, 3, false, {0, 2, 4}};

static Ref f_factorial_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_factorial(rt::PyFunction* fn, rt::Args args);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    S_factorial = rt::intern("factorial");
    S_int = rt::intern("int");
    S_print = rt::intern("print");
    S_range = rt::intern("range");
    K_1 = Obj::of(rt::intern("n"));
    K_2 = Obj::of(rt::intern("return"));
    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{S_factorial, S_print, S_int, S_range});
}

// the module body of fact_big.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    rt::module_started(m);                     // the __name__ its functions are made under (RL-1165)
    rt::module_cells(m, GLOBALS);
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4;
    frame.line = 4;
    t1 = rt::make_function(code_factorial_annotate, f_factorial_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_factorial, f_factorial, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_module_name(M, GLOBALS, 0, S_factorial, std::move(t2));
    frame.line = 11;
    t1 = rt::load_module_name(M, GLOBALS, 1, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 0, S_factorial);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(20)}, 0x0, true);
    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x1, true);
    t1 = Ref{};
    frame.line = 12;
    t1 = rt::load_module_name(M, GLOBALS, 1, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 0, S_factorial);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(25)}, 0x0, true);
    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x1, true);
    t1 = Ref{};
    frame.line = 13;
    t1 = rt::load_module_name(M, GLOBALS, 1, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 0, S_factorial);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(30)}, 0x0, true);
    t3 = rt::load_module_name(M, GLOBALS, 0, S_factorial);
    t3 = rt::invoke_moving(t3.release(), {Obj::small(28)}, 0x0, true);
    t4 = rt::arith<rt::BinOp::FloorDiv>(t2.get(), t3.get());
    t3 = Ref{};
    t2 = Ref{};
    t1 = rt::invoke_moving(t1.release(), {t4.release()}, 0x1, true);
    t1 = Ref{};
    return rt::none_ref();
}

// function factorial.__annotate__  (fact_big.py:4)
static Ref f_factorial_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_factorial_annotate, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format0;
    Ref _ann1;
    rt::bind_here(fn, args, {&_format0});
    rt::FrameGuard frame(code_factorial_annotate, M, _format0, _ann1);
    rt::StackValues stack_values(_ann1, _format0);
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 4;
    t1 = rt::load_fast(_format0, "_format0");
    bool taken1;
    if (rt::order_here<rt::CmpOp::Gt>(t1.get(), Obj::small(2), taken1)) {
        t1 = Ref{};
    } else {
        t2 = rt::order<rt::CmpOp::Gt>(t1.get(), Obj::small(2));
        t1 = Ref{};
        t3 = rt::truth_ref(t2.get());
        t2 = Ref{};
        taken1 = rt::test(t3);
    }
    if (taken1) {
        t1 = rt::builtin("NotImplementedError");
        rt::raise_type(t1.get(), Obj{}, false);
    }
    t1 = rt::build_map({}, {});
    _ann1 = std::move(t1);
    t1 = rt::load_global(M, GLOBALS, 2, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_1, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 2, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_2, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function factorial  (fact_big.py:4)
static Ref f_factorial(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_factorial, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref n;
    Ref result;
    Ref i;
    rt::bind_here(fn, args, {&n});
    rt::MarkedFrameGuard frame(code_factorial, M, n, result, i);
    BELLA_LOOK();
    Ref t1, t2, t3, t5;
    frame.line = 5;
    result = Ref::share(Obj::small(1));
    frame.line = 6;
    t1 = rt::load_global(M, GLOBALS, 3, S_range);
    rt::bound(n, "n");
    t3 = rt::arith<rt::BinOp::Add>(n.get(), Obj::small(1));
    bool rng1_on;
    std::int64_t rng1_at, rng1_step, rng1_left;
    rng1_on = rt::range_here(t1.get(), {Obj::small(2), t3.get()}, rng1_at, rng1_step, rng1_left);
    if (rng1_on) {
        t3 = Ref{};
        t1 = Ref{};
    } else {
        t1 = rt::invoke_moving(t1.release(), {Obj::small(2), t3.release()}, 0x2, true);
        t2 = rt::iter(t1.get());
        t1 = Ref{};
    }
    for (;; BELLA_LOOK()) {
        frame.line = 6;
        t3 = (rng1_on ? rt::range_step(rng1_at, rng1_step, rng1_left) : rt::for_next(t2.get()));
        if (rt::is_end(t3)) {
            t2 = Ref{};
            break;
        } else {
            i = std::move(t3);
            frame.line = 7;
            rt::bound(result, "result");
            rt::bound(i, "i");
            t5 = rt::arith<rt::BinOp::Mul, true>(result.get(), i.get());
            result = std::move(t5);
        }
    }
    frame.line = 8;
    t1 = rt::load_fast(result, "result");
    frame.returning();
    return std::move(t1);
}

}  // namespace bella::m_main
