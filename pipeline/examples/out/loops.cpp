// loops.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* S_gcd = nullptr;
static const rt::Str* S_int = nullptr;
static const rt::Str* S_k = nullptr;
static const rt::Str* S_n = nullptr;
static const rt::Str* S_print = nullptr;
static const rt::Str* S_range = nullptr;
static const rt::Str* S_signs = nullptr;
static const rt::Str* S_total = nullptr;
static Obj K_1, K_2, K_3, K_4, K_5, K_6, K_7, K_8, K_9, K_10;
static rt::Layout* GLOBALS = nullptr;   // the module's globals, a cell each (made once, lives to the end)

static const rt::Code code_module{"<module>", "<module>", "loops.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_gcd_annotate{"__annotate__", "gcd.__annotate__", "loops.py", 4, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_gcd{"gcd", "gcd", "loops.py", 4, 2, 0, 0, false, false, {"a", "b", "r"}, nullptr, true, {}, {}, 3, false, {0, 2, 4}};
static const rt::Code code_signs_annotate{"__annotate__", "signs.__annotate__", "loops.py", 12, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_signs{"signs", "signs", "loops.py", 12, 2, 0, 0, false, false, {"a", "b"}, nullptr, true, {}, {}, 3, false, {0, 2}};

static Ref f_gcd_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_gcd(rt::PyFunction* fn, rt::Args args);
static Ref f_signs_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_signs(rt::PyFunction* fn, rt::Args args);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    S_gcd = rt::intern("gcd");
    S_int = rt::intern("int");
    S_k = rt::intern("k");
    S_n = rt::intern("n");
    S_print = rt::intern("print");
    S_range = rt::intern("range");
    S_signs = rt::intern("signs");
    S_total = rt::intern("total");
    K_1 = Obj::of(rt::intern("never printed: the loop broke"));
    K_2 = Obj::of(rt::intern("total"));
    K_3 = Obj::of(rt::intern("gcd"));
    K_4 = Obj::of(rt::intern("while-else runs when the loop ends normally"));
    K_5 = Obj::of(rt::intern("and/or return operands:"));
    K_6 = Obj::of(rt::intern("bool ops:"));
    K_7 = Obj::of(rt::intern("shifts and bits:"));
    K_8 = Obj::of(rt::intern("a"));
    K_9 = Obj::of(rt::intern("b"));
    K_10 = Obj::of(rt::intern("return"));
    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{S_gcd, S_signs, S_total, S_range, S_n, S_print, S_k, S_int});
}

// the module body of loops.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    rt::module_started(m);                     // the __name__ its functions are made under (RL-1165)
    rt::module_cells(m, GLOBALS);
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8;
    frame.line = 4;
    t1 = rt::make_function(code_gcd_annotate, f_gcd_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_gcd, f_gcd, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_module_name(M, GLOBALS, 0, S_gcd, std::move(t2));
    frame.line = 12;
    t1 = rt::make_function(code_signs_annotate, f_signs_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_signs, f_signs, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_module_name(M, GLOBALS, 1, S_signs, std::move(t2));
    frame.line = 17;
    rt::store_module_name(M, GLOBALS, 2, S_total, Ref::share(Obj::small(0)));
    frame.line = 18;
    t1 = rt::load_module_name(M, GLOBALS, 3, S_range);
    t1 = rt::invoke_moving(t1.release(), {Obj::small(1), Obj::small(50)}, 0x0, true);
    t2 = rt::iter(t1.get());
    t1 = Ref{};
    bool ended1 = false;
    for (;; BELLA_LOOK()) {
        frame.line = 18;
        t3 = rt::for_next(t2.get());
        if (rt::is_end(t3)) {
            t2 = Ref{};
            ended1 = true;
            break;
        } else {
            rt::store_module_name(M, GLOBALS, 4, S_n, std::move(t3));
            frame.line = 19;
            t3 = rt::load_module_name(M, GLOBALS, 4, S_n);
            t4 = rt::arith<rt::BinOp::Mod>(t3.get(), Obj::small(7));
            t3 = Ref{};
            bool taken2;
            if (rt::order_here<rt::CmpOp::Eq>(t4.get(), Obj::small(0), taken2)) {
                t4 = Ref{};
            } else {
                t5 = rt::order<rt::CmpOp::Eq>(t4.get(), Obj::small(0));
                t4 = Ref{};
                t6 = rt::truth_ref(t5.get());
                t5 = Ref{};
                taken2 = rt::test(t6);
            }
            if (taken2) {
                frame.line = 20;
                continue;
            }
            frame.line = 21;
            t3 = rt::load_module_name(M, GLOBALS, 4, S_n);
            bool taken3;
            if (rt::order_here<rt::CmpOp::Gt>(t3.get(), Obj::small(40), taken3)) {
                t3 = Ref{};
            } else {
                t4 = rt::order<rt::CmpOp::Gt>(t3.get(), Obj::small(40));
                t3 = Ref{};
                t5 = rt::truth_ref(t4.get());
                t4 = Ref{};
                taken3 = rt::test(t5);
            }
            if (taken3) {
                frame.line = 22;
                t2 = Ref{};
                break;
            }
            frame.line = 23;
            t3 = rt::load_module_name(M, GLOBALS, 2, S_total);
            t4 = rt::load_module_name(M, GLOBALS, 4, S_n);
            t5 = rt::arith<rt::BinOp::Add, true>(t3.get(), t4.get());
            t4 = Ref{};
            t3 = Ref{};
            rt::store_module_name(M, GLOBALS, 2, S_total, std::move(t5));
        }
    }
    if (ended1) {
        frame.line = 25;
        t1 = rt::load_module_name(M, GLOBALS, 5, S_print);
        t1 = rt::invoke_moving(t1.release(), {K_1}, 0x0, true);
        t1 = Ref{};
    }
    frame.line = 26;
    t1 = rt::load_module_name(M, GLOBALS, 5, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 2, S_total);
    t3 = rt::load_module_name(M, GLOBALS, 0, S_gcd);
    t3 = rt::invoke_moving(t3.release(), {Obj::small(1071), Obj::small(462)}, 0x0, true);
    t4 = rt::load_module_name(M, GLOBALS, 0, S_gcd);
    t4 = rt::invoke_moving(t4.release(), {Obj::small(-48), Obj::small(18)}, 0x0, true);
    t1 = rt::invoke_moving(t1.release(), {K_2, t2.release(), K_3, t3.release(), t4.release()}, 0x1a, true);
    t1 = Ref{};
    frame.line = 28;
    rt::store_module_name(M, GLOBALS, 6, S_k, Ref::share(Obj::small(0)));
    frame.line = 29;
    bool ended4 = false;
    for (;; BELLA_LOOK()) {
        frame.line = 29;
        t1 = rt::load_module_name(M, GLOBALS, 6, S_k);
        bool taken5;
        if (rt::order_here<rt::CmpOp::Lt>(t1.get(), Obj::small(10), taken5)) {
            t1 = Ref{};
        } else {
            t2 = rt::order<rt::CmpOp::Lt>(t1.get(), Obj::small(10));
            t1 = Ref{};
            t3 = rt::truth_ref(t2.get());
            t2 = Ref{};
            taken5 = rt::test(t3);
        }
        if (taken5) {
            frame.line = 30;
            t1 = rt::load_module_name(M, GLOBALS, 6, S_k);
            t2 = rt::arith<rt::BinOp::Add, true>(t1.get(), Obj::small(3));
            t1 = Ref{};
            rt::store_module_name(M, GLOBALS, 6, S_k, std::move(t2));
        } else {
            ended4 = true;
            break;
        }
    }
    if (ended4) {
        frame.line = 32;
        t1 = rt::load_module_name(M, GLOBALS, 5, S_print);
        t2 = rt::load_module_name(M, GLOBALS, 6, S_k);
        t1 = rt::invoke_moving(t1.release(), {K_4, t2.release()}, 0x2, true);
        t1 = Ref{};
    }
    frame.line = 34;
    t1 = rt::load_module_name(M, GLOBALS, 5, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 1, S_signs);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(7), Obj::small(2)}, 0x0, true);
    t3 = rt::load_module_name(M, GLOBALS, 1, S_signs);
    t3 = rt::invoke_moving(t3.release(), {Obj::small(-7), Obj::small(2)}, 0x0, true);
    t4 = rt::load_module_name(M, GLOBALS, 1, S_signs);
    t4 = rt::invoke_moving(t4.release(), {Obj::small(7), Obj::small(-2)}, 0x0, true);
    t1 = rt::invoke_moving(t1.release(), {t2.release(), t3.release(), t4.release()}, 0x7, true);
    t1 = Ref{};
    frame.line = 35;
    t1 = rt::load_module_name(M, GLOBALS, 5, S_print);
    t2 = rt::truth_ref(Obj::small(0));
    if (rt::test(t2)) {
        t2 = Ref::share(Obj::small(0));
    } else {
        t2 = Ref::share(Obj::small(5));
    }
    t3 = rt::truth_ref(Obj::small(3));
    if (rt::test(t3)) {
        t3 = Ref::share(Obj::small(0));
    } else {
        t3 = Ref::share(Obj::small(3));
    }
    t4 = rt::truth_ref(Obj::small(2));
    if (rt::test(t4)) {
        t4 = Ref::share(Obj::small(4));
    } else {
        t4 = Ref::share(Obj::small(2));
    }
    t5 = rt::truth_ref(Obj::small(0));
    if (rt::test(t5)) {
        t5 = Ref::share(Obj::small(0));
    } else {
        t5 = Ref::share(Obj::small(0));
    }
    t1 = rt::invoke_moving(t1.release(), {K_5, t2.release(), t3.release(), t4.release(), t5.release()}, 0x1e, true);
    t1 = Ref{};
    frame.line = 36;
    t1 = rt::load_module_name(M, GLOBALS, 5, S_print);
    t2 = rt::order<rt::CmpOp::Lt>(Obj::small(1), Obj::small(2));
    t3 = rt::truth_ref(t2.get());
    if (rt::test(t3)) {
        t2 = Ref{};
        t3 = rt::order<rt::CmpOp::Gt>(Obj::small(3), Obj::small(2));
    } else {
        t3 = Ref::share(t2.get());
        t2 = Ref{};
    }
    t4 = rt::order<rt::CmpOp::Lt>(Obj::small(1), Obj::small(2));
    t5 = rt::truth_ref(t4.get());
    t4 = Ref{};
    t6 = Ref::steal(rt::boolean(!rt::is_true_obj(t5.get())));
    t5 = Ref{};
    bool taken6;
    if (rt::order_here<rt::CmpOp::Gt>(Obj::small(2), Obj::small(1), taken6)) {
    } else {
        t7 = rt::order<rt::CmpOp::Gt>(Obj::small(2), Obj::small(1));
        t8 = rt::truth_ref(t7.get());
        t7 = Ref{};
        taken6 = rt::test(t8);
    }
    if (taken6) {
        t7 = Ref::share(Obj::small(5));
    } else {
        t7 = Ref::share(Obj::small(6));
    }
    t1 = rt::invoke_moving(t1.release(), {K_6, t3.release(), t6.release(), t7.release()}, 0xe, true);
    t1 = Ref{};
    frame.line = 37;
    t1 = rt::load_module_name(M, GLOBALS, 5, S_print);
    t1 = rt::invoke_moving(t1.release(), {K_7, Obj::small(1099511627776LL), Obj::small(-1), Obj::small(2), Obj::small(7), Obj::small(5), Obj::small(-6), Obj::small(1048576)}, 0x0, true);
    t1 = Ref{};
    return rt::none_ref();
}

// function gcd.__annotate__  (loops.py:4)
static Ref f_gcd_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_gcd_annotate, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format0;
    Ref _ann1;
    rt::bind(fn, args, {&_format0});
    rt::FrameGuard frame(code_gcd_annotate, M, _format0, _ann1);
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
    t1 = rt::load_global(M, GLOBALS, 7, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_8, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 7, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_9, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 7, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_10, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function gcd  (loops.py:4)
static Ref f_gcd(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_gcd, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref a;
    Ref b;
    Ref r;
    rt::bind(fn, args, {&a, &b});
    rt::FrameGuard frame(code_gcd, M, a, b, r);
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 5;
    for (;; BELLA_LOOK()) {
        frame.line = 5;
        t1 = rt::load_fast(b, "b");
        bool taken1;
        if (rt::order_here<rt::CmpOp::Ne>(t1.get(), Obj::small(0), taken1)) {
            t1 = Ref{};
        } else {
            t2 = rt::order<rt::CmpOp::Ne>(t1.get(), Obj::small(0));
            t1 = Ref{};
            t3 = rt::truth_ref(t2.get());
            t2 = Ref{};
            taken1 = rt::test(t3);
        }
        if (taken1) {
            frame.line = 6;
            t1 = rt::load_fast(a, "a");
            t2 = rt::load_fast(b, "b");
            t3 = rt::arith<rt::BinOp::Mod>(t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            r = std::move(t3);
            frame.line = 7;
            t1 = rt::load_fast(b, "b");
            a = std::move(t1);
            frame.line = 8;
            t1 = rt::load_fast(r, "r");
            b = std::move(t1);
        } else {
            break;
        }
    }
    frame.line = 9;
    t1 = rt::load_fast(a, "a");
    return std::move(t1);
}

// function signs.__annotate__  (loops.py:12)
static Ref f_signs_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_signs_annotate, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format3;
    Ref _ann4;
    rt::bind(fn, args, {&_format3});
    rt::FrameGuard frame(code_signs_annotate, M, _format3, _ann4);
    rt::StackValues stack_values(_ann4, _format3);
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 12;
    t1 = rt::load_fast(_format3, "_format3");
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
    _ann4 = std::move(t1);
    t1 = rt::load_global(M, GLOBALS, 7, S_int);
    t2 = rt::load_fast(_ann4, "_ann4");
    rt::store_subscript(t2.get(), K_8, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 7, S_int);
    t2 = rt::load_fast(_ann4, "_ann4");
    rt::store_subscript(t2.get(), K_9, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 7, S_int);
    t2 = rt::load_fast(_ann4, "_ann4");
    rt::store_subscript(t2.get(), K_10, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann4, "_ann4");
    return std::move(t1);
}

// function signs  (loops.py:12)
static Ref f_signs(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_signs, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref a;
    Ref b;
    rt::bind(fn, args, {&a, &b});
    rt::FrameGuard frame(code_signs, M, a, b);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12, t13, t14, t15, t16, t17, t18, t19, t20, t21, t22, t23, t24, t25;
    frame.line = 13;
    t1 = rt::load_global(M, GLOBALS, 5, S_print);
    t2 = rt::load_fast(a, "a");
    t3 = rt::load_fast(b, "b");
    t4 = rt::load_fast(a, "a");
    t5 = rt::load_fast(b, "b");
    t6 = rt::arith<rt::BinOp::FloorDiv>(t4.get(), t5.get());
    t5 = Ref{};
    t4 = Ref{};
    t7 = rt::load_fast(a, "a");
    t8 = rt::load_fast(b, "b");
    t9 = rt::arith<rt::BinOp::Mod>(t7.get(), t8.get());
    t8 = Ref{};
    t7 = Ref{};
    t10 = rt::load_fast(a, "a");
    t11 = rt::unary_neg(t10.get());
    t10 = Ref{};
    t12 = rt::load_fast(b, "b");
    t13 = rt::arith<rt::BinOp::FloorDiv>(t11.get(), t12.get());
    t12 = Ref{};
    t11 = Ref{};
    t14 = rt::load_fast(a, "a");
    t15 = rt::unary_neg(t14.get());
    t14 = Ref{};
    t16 = rt::load_fast(b, "b");
    t17 = rt::arith<rt::BinOp::Mod>(t15.get(), t16.get());
    t16 = Ref{};
    t15 = Ref{};
    t18 = rt::load_fast(a, "a");
    t19 = rt::load_fast(b, "b");
    t20 = rt::unary_neg(t19.get());
    t19 = Ref{};
    t21 = rt::arith<rt::BinOp::FloorDiv>(t18.get(), t20.get());
    t20 = Ref{};
    t18 = Ref{};
    t22 = rt::load_fast(a, "a");
    t23 = rt::load_fast(b, "b");
    t24 = rt::unary_neg(t23.get());
    t23 = Ref{};
    t25 = rt::arith<rt::BinOp::Mod>(t22.get(), t24.get());
    t24 = Ref{};
    t22 = Ref{};
    t1 = rt::invoke_moving(t1.release(), {t2.release(), t3.release(), t6.release(), t9.release(), t13.release(), t17.release(), t21.release(), t25.release()}, 0xff, true);
    t1 = Ref{};
    frame.line = 14;
    t1 = rt::load_fast(a, "a");
    t2 = rt::load_fast(b, "b");
    t3 = rt::arith<rt::BinOp::FloorDiv>(t1.get(), t2.get());
    t2 = Ref{};
    t1 = Ref{};
    t4 = rt::load_fast(a, "a");
    t5 = rt::load_fast(b, "b");
    t6 = rt::arith<rt::BinOp::Mod>(t4.get(), t5.get());
    t5 = Ref{};
    t4 = Ref{};
    t7 = rt::arith<rt::BinOp::Add>(t3.get(), t6.get());
    t6 = Ref{};
    t3 = Ref{};
    return std::move(t7);
}

}  // namespace bella::m_main
