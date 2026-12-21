// fib.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* S_fib = nullptr;
static const rt::Str* S_i = nullptr;
static const rt::Str* S_int = nullptr;
static const rt::Str* S_print = nullptr;
static const rt::Str* S_range = nullptr;
static Obj K_1, K_2, K_3;
static rt::Layout* GLOBALS = nullptr;   // the module's globals, a cell each (made once, lives to the end)

static const rt::Code code_module{"<module>", "<module>", "fib.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_fib_annotate{"__annotate__", "fib.__annotate__", "fib.py", 4, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_fib{"fib", "fib", "fib.py", 4, 1, 0, 0, false, false, {"n"}, nullptr, true, {}, {}, 3, false, {0}};

static Ref f_fib_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_fib(rt::PyFunction* fn, rt::Args args);
static rt::Owned f_fib_body(rt::PyFunction* fn, Obj tva0);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    S_fib = rt::intern("fib");
    S_i = rt::intern("i");
    S_int = rt::intern("int");
    S_print = rt::intern("print");
    S_range = rt::intern("range");
    K_1 = Obj::of(rt::intern("fib(60) fits the 63-bit immediate:"));
    K_2 = Obj::of(rt::intern("n"));
    K_3 = Obj::of(rt::intern("return"));
    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{S_fib, S_range, S_i, S_print, S_int});
}

// the module body of fib.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    rt::module_started(m);                     // the __name__ its functions are made under (RL-1165)
    rt::module_cells(m, GLOBALS);
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6;
    frame.line = 4;
    t1 = rt::make_function(code_fib_annotate, f_fib_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_fib, f_fib, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_module_name(M, GLOBALS, 0, S_fib, std::move(t2));
    frame.line = 10;
    t1 = rt::load_module_name(M, GLOBALS, 1, S_range);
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
            rt::store_module_name(M, GLOBALS, 2, S_i, std::move(t3));
            frame.line = 11;
            t3 = rt::load_module_name(M, GLOBALS, 3, S_print);
            t4 = rt::load_module_name(M, GLOBALS, 2, S_i);
            t5 = rt::load_module_name(M, GLOBALS, 0, S_fib);
            t6 = rt::load_module_name(M, GLOBALS, 2, S_i);
            t5 = rt::invoke_moving(t5.release(), {t6.release()}, 0x1, true);
            t3 = rt::invoke_moving(t3.release(), {t4.release(), t5.release()}, 0x3, true);
            t3 = Ref{};
        }
    }
    frame.line = 12;
    t1 = rt::load_module_name(M, GLOBALS, 3, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 0, S_fib);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(30)}, 0x0, true);
    t3 = rt::arith<rt::BinOp::Mul>(t2.get(), Obj::small(1000));
    t2 = Ref{};
    t4 = rt::order<rt::CmpOp::Gt>(Obj::small(60), Obj::small(30));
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
    t1 = rt::load_global(M, GLOBALS, 4, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_2, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 4, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_3, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function fib  (fib.py:4)
static Ref f_fib(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_fib, fn, args);
    Ref n;
    rt::bind(fn, args, {&n});
    return Ref::steal(f_fib_body(fn, n.release()).release());
}
// the body of fib: from its entry, or entered directly by a typed body's call; its parameters'
// references are handed to it, and it lets them go as the function's frame does
static rt::Owned f_fib_body(rt::PyFunction* fn, Obj tva0) {
    rt::Param tvp0{tva0}; Ref& n = tvp0.ref();
    if (rt::stack_short()) [[unlikely]] { auto again = [&] { return f_fib_body(fn, n.release()); }; return rt::on_new_segment_with(again); }
    [[maybe_unused]] rt::Module* M = fn->module;
    rt::MarkedFrameGuard frame(code_fib, M, n);
    BELLA_LOOK();
    // typed body of fib (phase 2): what its guards prove, entered directly; the boxed body below runs otherwise
    {
        // int admits bool and subclasses: they take the boxed body (the author, 2026-11-03)
        if (!rt::is_exact_int(n.get())) goto boxed_0;
        frame.line = 5;
        const Obj tv1 = n.get();
        const bool tv2 = rt::int_compare(rt::CmpOp::Lt, tv1, Obj::small(2));
        if (tv2) {
            frame.line = 6;
            const Obj tv4 = n.get();
            frame.returning();
            return rt::Owned::share(tv4);
        }
        frame.line = 7;
        rt::Owned tv5 = rt::load_global_cell(M, GLOBALS, 0, S_fib);
        const Obj tv6 = n.get();
        rt::Owned tv7 = rt::sub_fast(tv6, Obj::small(1));
        rt::Owned tv8;
        if (rt::is_function_of(tv5.get(), &code_fib)) {
            tv8 = f_fib_body(rt::as_function(tv5.get()), tv7.release());
            tv5.reset();
        } else {
            tv8 = rt::invoke_moving(tv5.release(), {tv7.release()}, 1, true);
        }
        rt::Owned tv9 = rt::load_global_cell(M, GLOBALS, 0, S_fib);
        const Obj tv10 = n.get();
        rt::Owned tv11 = rt::sub_fast(tv10, Obj::small(2));
        rt::Owned tv12;
        if (rt::is_function_of(tv9.get(), &code_fib)) {
            tv12 = f_fib_body(rt::as_function(tv9.get()), tv11.release());
            tv9.reset();
        } else {
            tv12 = rt::invoke_moving(tv9.release(), {tv11.release()}, 1, true);
        }
        rt::Owned tv13 = rt::add_fast(tv8.get(), tv12.get());
        tv12.reset();
        tv8.reset();
        frame.returning();
        return std::move(tv13);
    }
    // the boxed body: what runs when a guard of the typed body does not hold
boxed_0:;
    Ref t1, t2, t3, t4;
    frame.line = 5;
    t1 = rt::load_fast(n, "n");
    t2 = rt::order<rt::CmpOp::Lt>(t1.get(), Obj::small(2));
    t1 = Ref{};
    t3 = rt::truth_ref(t2.get());
    t2 = Ref{};
    if (rt::test(t3)) {
        frame.line = 6;
        t1 = rt::load_fast(n, "n");
        frame.returning();
        return std::move(t1);
    }
    frame.line = 7;
    t1 = rt::load_global(M, GLOBALS, 0, S_fib);
    t2 = rt::load_fast(n, "n");
    t3 = rt::arith<rt::BinOp::Sub>(t2.get(), Obj::small(1));
    t2 = Ref{};
    t1 = rt::invoke_moving(t1.release(), {t3.release()}, 0x1, true);
    t2 = rt::load_global(M, GLOBALS, 0, S_fib);
    t3 = rt::load_fast(n, "n");
    t4 = rt::arith<rt::BinOp::Sub>(t3.get(), Obj::small(2));
    t3 = Ref{};
    t2 = rt::invoke_moving(t2.release(), {t4.release()}, 0x1, true);
    t3 = rt::arith<rt::BinOp::Add>(t1.get(), t2.get());
    t2 = Ref{};
    t1 = Ref{};
    frame.returning();
    return std::move(t3);
}

}  // namespace bella::m_main
