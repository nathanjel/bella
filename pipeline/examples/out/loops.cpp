// loops.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* const S_gcd = rt::intern("gcd");
static const rt::Str* const S_int = rt::intern("int");
static const rt::Str* const S_k = rt::intern("k");
static const rt::Str* const S_n = rt::intern("n");
static const rt::Str* const S_print = rt::intern("print");
static const rt::Str* const S_range = rt::intern("range");
static const rt::Str* const S_signs = rt::intern("signs");
static const rt::Str* const S_total = rt::intern("total");
static Obj K_1, K_2, K_3, K_4, K_5, K_6, K_7, K_8, K_9, K_10;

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
}

// the module body of loops.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9, t10;
    frame.line = 4;
    t1 = rt::make_function(code_gcd_annotate, f_gcd_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_gcd, f_gcd, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_name(ns, S_gcd, std::move(t2));
    frame.line = 12;
    t1 = rt::make_function(code_signs_annotate, f_signs_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_signs, f_signs, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_name(ns, S_signs, std::move(t2));
    frame.line = 17;
    rt::store_name(ns, S_total, Ref::share(Obj::small(0)));
    frame.line = 18;
    t1 = rt::load_name(ns, M, S_range);
    t2 = rt::invoke(t1.get(), {Obj::small(1), Obj::small(50)});
    t1 = Ref{};
    t3 = rt::iter(t2.get());
    t2 = Ref{};
    bool ended1 = false;
    for (;; BELLA_LOOK()) {
        frame.line = 18;
        t4 = rt::for_next(t3.get());
        if (rt::is_end(t4)) {
            t3 = Ref{};
            ended1 = true;
            break;
        } else {
            rt::store_name(ns, S_n, std::move(t4));
            frame.line = 19;
            t4 = rt::load_name(ns, M, S_n);
            t5 = rt::binary(rt::BinOp::Mod, t4.get(), Obj::small(7));
            t4 = Ref{};
            t6 = rt::compare(rt::CmpOp::Eq, t5.get(), Obj::small(0));
            t5 = Ref{};
            t7 = rt::truth_ref(t6.get());
            t6 = Ref{};
            if (rt::test(t7)) {
                frame.line = 20;
                continue;
            }
            frame.line = 21;
            t4 = rt::load_name(ns, M, S_n);
            t5 = rt::compare(rt::CmpOp::Gt, t4.get(), Obj::small(40));
            t4 = Ref{};
            t6 = rt::truth_ref(t5.get());
            t5 = Ref{};
            if (rt::test(t6)) {
                frame.line = 22;
                t3 = Ref{};
                break;
            }
            frame.line = 23;
            t4 = rt::load_name(ns, M, S_total);
            t5 = rt::load_name(ns, M, S_n);
            t6 = rt::inplace(rt::BinOp::Add, t4.get(), t5.get());
            t5 = Ref{};
            t4 = Ref{};
            rt::store_name(ns, S_total, std::move(t6));
        }
    }
    if (ended1) {
        frame.line = 25;
        t1 = rt::load_name(ns, M, S_print);
        t2 = rt::invoke(t1.get(), {K_1});
        t1 = Ref{};
        t2 = Ref{};
    }
    frame.line = 26;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::load_name(ns, M, S_total);
    t3 = rt::load_name(ns, M, S_gcd);
    t4 = rt::invoke(t3.get(), {Obj::small(1071), Obj::small(462)});
    t3 = Ref{};
    t5 = rt::load_name(ns, M, S_gcd);
    t6 = rt::unary_neg(Obj::small(48));
    t7 = rt::invoke(t5.get(), {t6.get(), Obj::small(18)});
    t6 = Ref{};
    t5 = Ref{};
    t8 = rt::invoke(t1.get(), {K_2, t2.get(), K_3, t4.get(), t7.get()});
    t7 = Ref{};
    t4 = Ref{};
    t2 = Ref{};
    t1 = Ref{};
    t8 = Ref{};
    frame.line = 28;
    rt::store_name(ns, S_k, Ref::share(Obj::small(0)));
    frame.line = 29;
    bool ended2 = false;
    for (;; BELLA_LOOK()) {
        frame.line = 29;
        t1 = rt::load_name(ns, M, S_k);
        t2 = rt::compare(rt::CmpOp::Lt, t1.get(), Obj::small(10));
        t1 = Ref{};
        t3 = rt::truth_ref(t2.get());
        t2 = Ref{};
        if (rt::test(t3)) {
            frame.line = 30;
            t1 = rt::load_name(ns, M, S_k);
            t2 = rt::inplace(rt::BinOp::Add, t1.get(), Obj::small(3));
            t1 = Ref{};
            rt::store_name(ns, S_k, std::move(t2));
        } else {
            ended2 = true;
            break;
        }
    }
    if (ended2) {
        frame.line = 32;
        t1 = rt::load_name(ns, M, S_print);
        t2 = rt::load_name(ns, M, S_k);
        t3 = rt::invoke(t1.get(), {K_4, t2.get()});
        t2 = Ref{};
        t1 = Ref{};
        t3 = Ref{};
    }
    frame.line = 34;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::load_name(ns, M, S_signs);
    t3 = rt::invoke(t2.get(), {Obj::small(7), Obj::small(2)});
    t2 = Ref{};
    t4 = rt::load_name(ns, M, S_signs);
    t5 = rt::unary_neg(Obj::small(7));
    t6 = rt::invoke(t4.get(), {t5.get(), Obj::small(2)});
    t5 = Ref{};
    t4 = Ref{};
    t7 = rt::load_name(ns, M, S_signs);
    t8 = rt::unary_neg(Obj::small(2));
    t9 = rt::invoke(t7.get(), {Obj::small(7), t8.get()});
    t8 = Ref{};
    t7 = Ref{};
    t10 = rt::invoke(t1.get(), {t3.get(), t6.get(), t9.get()});
    t9 = Ref{};
    t6 = Ref{};
    t3 = Ref{};
    t1 = Ref{};
    t10 = Ref{};
    frame.line = 35;
    t1 = rt::load_name(ns, M, S_print);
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
    t6 = rt::invoke(t1.get(), {K_5, t2.get(), t3.get(), t4.get(), t5.get()});
    t5 = Ref{};
    t4 = Ref{};
    t3 = Ref{};
    t2 = Ref{};
    t1 = Ref{};
    t6 = Ref{};
    frame.line = 36;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::compare(rt::CmpOp::Lt, Obj::small(1), Obj::small(2));
    t3 = rt::truth_ref(t2.get());
    if (rt::test(t3)) {
        t2 = Ref{};
        t3 = rt::compare(rt::CmpOp::Gt, Obj::small(3), Obj::small(2));
    } else {
        t3 = Ref::share(t2.get());
        t2 = Ref{};
    }
    t4 = rt::compare(rt::CmpOp::Lt, Obj::small(1), Obj::small(2));
    t5 = rt::truth_ref(t4.get());
    t4 = Ref{};
    t6 = Ref::steal(rt::boolean(!rt::is_true_obj(t5.get())));
    t5 = Ref{};
    t7 = rt::compare(rt::CmpOp::Gt, Obj::small(2), Obj::small(1));
    t8 = rt::truth_ref(t7.get());
    t7 = Ref{};
    if (rt::test(t8)) {
        t7 = Ref::share(Obj::small(5));
    } else {
        t7 = Ref::share(Obj::small(6));
    }
    t8 = rt::invoke(t1.get(), {K_6, t3.get(), t6.get(), t7.get()});
    t7 = Ref{};
    t6 = Ref{};
    t3 = Ref{};
    t1 = Ref{};
    t8 = Ref{};
    frame.line = 37;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::binary(rt::BinOp::LShift, Obj::small(1), Obj::small(40));
    t3 = rt::unary_neg(Obj::small(1));
    t4 = rt::binary(rt::BinOp::RShift, t3.get(), Obj::small(3));
    t3 = Ref{};
    t5 = rt::binary(rt::BinOp::And, Obj::small(6), Obj::small(3));
    t6 = rt::binary(rt::BinOp::Or, Obj::small(6), Obj::small(3));
    t7 = rt::binary(rt::BinOp::Xor, Obj::small(6), Obj::small(3));
    t8 = rt::unary_invert(Obj::small(5));
    t9 = rt::binary(rt::BinOp::Pow, Obj::small(2), Obj::small(20));
    t10 = rt::invoke(t1.get(), {K_7, t2.get(), t4.get(), t5.get(), t6.get(), t7.get(), t8.get(), t9.get()});
    t9 = Ref{};
    t8 = Ref{};
    t7 = Ref{};
    t6 = Ref{};
    t5 = Ref{};
    t4 = Ref{};
    t2 = Ref{};
    t1 = Ref{};
    t10 = Ref{};
    return rt::none_ref();
}

// function gcd.__annotate__  (loops.py:4)
static Ref f_gcd_annotate(rt::PyFunction* fn, rt::Args args) {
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
    rt::setitem(t2.get(), K_8, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_9, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_10, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function gcd  (loops.py:4)
static Ref f_gcd(rt::PyFunction* fn, rt::Args args) {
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
        t2 = rt::compare(rt::CmpOp::Ne, t1.get(), Obj::small(0));
        t1 = Ref{};
        t3 = rt::truth_ref(t2.get());
        t2 = Ref{};
        if (rt::test(t3)) {
            frame.line = 6;
            t1 = rt::load_fast(a, "a");
            t2 = rt::load_fast(b, "b");
            t3 = rt::binary(rt::BinOp::Mod, t1.get(), t2.get());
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
    t2 = rt::compare(rt::CmpOp::Gt, t1.get(), Obj::small(2));
    t1 = Ref{};
    t3 = rt::truth_ref(t2.get());
    t2 = Ref{};
    if (rt::test(t3)) {
        t1 = rt::builtin("NotImplementedError");
        rt::raise_type(t1.get(), Obj{}, false);
    }
    t1 = rt::build_map({}, {});
    _ann4 = std::move(t1);
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann4, "_ann4");
    rt::setitem(t2.get(), K_8, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann4, "_ann4");
    rt::setitem(t2.get(), K_9, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann4, "_ann4");
    rt::setitem(t2.get(), K_10, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann4, "_ann4");
    return std::move(t1);
}

// function signs  (loops.py:12)
static Ref f_signs(rt::PyFunction* fn, rt::Args args) {
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref a;
    Ref b;
    rt::bind(fn, args, {&a, &b});
    rt::FrameGuard frame(code_signs, M, a, b);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12, t13, t14, t15, t16, t17, t18, t19, t20, t21, t22, t23, t24, t25, t26;
    frame.line = 13;
    t1 = rt::load_global(M, S_print);
    t2 = rt::load_fast(a, "a");
    t3 = rt::load_fast(b, "b");
    t4 = rt::load_fast(a, "a");
    t5 = rt::load_fast(b, "b");
    t6 = rt::binary(rt::BinOp::FloorDiv, t4.get(), t5.get());
    t5 = Ref{};
    t4 = Ref{};
    t7 = rt::load_fast(a, "a");
    t8 = rt::load_fast(b, "b");
    t9 = rt::binary(rt::BinOp::Mod, t7.get(), t8.get());
    t8 = Ref{};
    t7 = Ref{};
    t10 = rt::load_fast(a, "a");
    t11 = rt::unary_neg(t10.get());
    t10 = Ref{};
    t12 = rt::load_fast(b, "b");
    t13 = rt::binary(rt::BinOp::FloorDiv, t11.get(), t12.get());
    t12 = Ref{};
    t11 = Ref{};
    t14 = rt::load_fast(a, "a");
    t15 = rt::unary_neg(t14.get());
    t14 = Ref{};
    t16 = rt::load_fast(b, "b");
    t17 = rt::binary(rt::BinOp::Mod, t15.get(), t16.get());
    t16 = Ref{};
    t15 = Ref{};
    t18 = rt::load_fast(a, "a");
    t19 = rt::load_fast(b, "b");
    t20 = rt::unary_neg(t19.get());
    t19 = Ref{};
    t21 = rt::binary(rt::BinOp::FloorDiv, t18.get(), t20.get());
    t20 = Ref{};
    t18 = Ref{};
    t22 = rt::load_fast(a, "a");
    t23 = rt::load_fast(b, "b");
    t24 = rt::unary_neg(t23.get());
    t23 = Ref{};
    t25 = rt::binary(rt::BinOp::Mod, t22.get(), t24.get());
    t24 = Ref{};
    t22 = Ref{};
    t26 = rt::invoke(t1.get(), {t2.get(), t3.get(), t6.get(), t9.get(), t13.get(), t17.get(), t21.get(), t25.get()});
    t25 = Ref{};
    t21 = Ref{};
    t17 = Ref{};
    t13 = Ref{};
    t9 = Ref{};
    t6 = Ref{};
    t3 = Ref{};
    t2 = Ref{};
    t1 = Ref{};
    t26 = Ref{};
    frame.line = 14;
    t1 = rt::load_fast(a, "a");
    t2 = rt::load_fast(b, "b");
    t3 = rt::binary(rt::BinOp::FloorDiv, t1.get(), t2.get());
    t2 = Ref{};
    t1 = Ref{};
    t4 = rt::load_fast(a, "a");
    t5 = rt::load_fast(b, "b");
    t6 = rt::binary(rt::BinOp::Mod, t4.get(), t5.get());
    t5 = Ref{};
    t4 = Ref{};
    t7 = rt::binary(rt::BinOp::Add, t3.get(), t6.get());
    t6 = Ref{};
    t3 = Ref{};
    return std::move(t7);
}

}  // namespace bella::m_main
