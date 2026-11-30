// mandelbrot.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* const S_ci = rt::intern("ci");
static const rt::Str* const S_cr = rt::intern("cr");
static const rt::Str* const S_escape_time = rt::intern("escape_time");
static const rt::Str* const S_height = rt::intern("height");
static const rt::Str* const S_inside = rt::intern("inside");
static const rt::Str* const S_int = rt::intern("int");
static const rt::Str* const S_limit = rt::intern("limit");
static const rt::Str* const S_n = rt::intern("n");
static const rt::Str* const S_print = rt::intern("print");
static const rt::Str* const S_range = rt::intern("range");
static const rt::Str* const S_row = rt::intern("row");
static const rt::Str* const S_total = rt::intern("total");
static const rt::Str* const S_width = rt::intern("width");
static const rt::Str* const S_x = rt::intern("x");
static const rt::Str* const S_y = rt::intern("y");
static Obj K_1, K_2, K_3, K_4, K_5, K_6;

static const rt::Code code_module{"<module>", "<module>", "mandelbrot.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_escape_time_annotate{"__annotate__", "escape_time.__annotate__", "mandelbrot.py", 7, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_escape_time{"escape_time", "escape_time", "mandelbrot.py", 7, 3, 0, 0, false, false, {"cr", "ci", "limit", "zr", "zi", "n", "zr2", "zi2"}, nullptr, true, {}, {}, 3, false, {0, 2, 4, 6, 8, 10, 12, 14}};

static Ref f_escape_time_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_escape_time(rt::PyFunction* fn, rt::Args args);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    K_1 = Obj::of(rt::intern("points inside:"));
    K_2 = Obj::of(rt::intern("total escape time:"));
    K_3 = Obj::of(rt::intern("cr"));
    K_4 = Obj::of(rt::intern("ci"));
    K_5 = Obj::of(rt::intern("limit"));
    K_6 = Obj::of(rt::intern("return"));
}

// the module body of mandelbrot.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12, t13, t14;
    frame.line = 7;
    t1 = rt::make_function(code_escape_time_annotate, f_escape_time_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_escape_time, f_escape_time, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_name(ns, S_escape_time, std::move(t2));
    frame.line = 22;
    rt::store_name(ns, S_width, Ref::share(Obj::small(64)));
    frame.line = 23;
    rt::store_name(ns, S_height, Ref::share(Obj::small(24)));
    frame.line = 24;
    rt::store_name(ns, S_limit, Ref::share(Obj::small(100)));
    frame.line = 25;
    rt::store_name(ns, S_total, Ref::share(Obj::small(0)));
    frame.line = 26;
    rt::store_name(ns, S_inside, Ref::share(Obj::small(0)));
    frame.line = 27;
    t1 = rt::load_name(ns, M, S_range);
    t2 = rt::load_name(ns, M, S_height);
    t3 = rt::invoke(t1.get(), {t2.get()});
    t2 = Ref{};
    t1 = Ref{};
    t4 = rt::iter(t3.get());
    t3 = Ref{};
    for (;; BELLA_LOOK()) {
        frame.line = 27;
        t5 = rt::for_next(t4.get());
        if (rt::is_end(t5)) {
            t4 = Ref{};
            break;
        } else {
            rt::store_name(ns, S_y, std::move(t5));
            frame.line = 28;
            t5 = rt::load_name(ns, M, S_y);
            t6 = rt::binary(rt::BinOp::Mul, t5.get(), Obj::small(8192));
            t5 = Ref{};
            t7 = rt::load_name(ns, M, S_height);
            t8 = rt::binary(rt::BinOp::Sub, t7.get(), Obj::small(1));
            t7 = Ref{};
            t9 = rt::binary(rt::BinOp::FloorDiv, t6.get(), t8.get());
            t8 = Ref{};
            t6 = Ref{};
            t10 = rt::binary(rt::BinOp::Sub, t9.get(), Obj::small(4096));
            t9 = Ref{};
            rt::store_name(ns, S_ci, std::move(t10));
            frame.line = 29;
            rt::store_name(ns, S_row, Ref::share(Obj::small(0)));
            frame.line = 30;
            t5 = rt::load_name(ns, M, S_range);
            t6 = rt::load_name(ns, M, S_width);
            t7 = rt::invoke(t5.get(), {t6.get()});
            t6 = Ref{};
            t5 = Ref{};
            t8 = rt::iter(t7.get());
            t7 = Ref{};
            for (;; BELLA_LOOK()) {
                frame.line = 30;
                t9 = rt::for_next(t8.get());
                if (rt::is_end(t9)) {
                    t8 = Ref{};
                    break;
                } else {
                    rt::store_name(ns, S_x, std::move(t9));
                    frame.line = 31;
                    t9 = rt::load_name(ns, M, S_x);
                    t10 = rt::binary(rt::BinOp::Mul, t9.get(), Obj::small(12288));
                    t9 = Ref{};
                    t11 = rt::load_name(ns, M, S_width);
                    t12 = rt::binary(rt::BinOp::Sub, t11.get(), Obj::small(1));
                    t11 = Ref{};
                    t13 = rt::binary(rt::BinOp::FloorDiv, t10.get(), t12.get());
                    t12 = Ref{};
                    t10 = Ref{};
                    t14 = rt::binary(rt::BinOp::Sub, t13.get(), Obj::small(8192));
                    t13 = Ref{};
                    rt::store_name(ns, S_cr, std::move(t14));
                    frame.line = 32;
                    t9 = rt::load_name(ns, M, S_escape_time);
                    t10 = rt::load_name(ns, M, S_cr);
                    t11 = rt::load_name(ns, M, S_ci);
                    t12 = rt::load_name(ns, M, S_limit);
                    t13 = rt::invoke(t9.get(), {t10.get(), t11.get(), t12.get()});
                    t12 = Ref{};
                    t11 = Ref{};
                    t10 = Ref{};
                    t9 = Ref{};
                    rt::store_name(ns, S_n, std::move(t13));
                    frame.line = 33;
                    t9 = rt::load_name(ns, M, S_total);
                    t10 = rt::load_name(ns, M, S_n);
                    t11 = rt::inplace(rt::BinOp::Add, t9.get(), t10.get());
                    t10 = Ref{};
                    t9 = Ref{};
                    rt::store_name(ns, S_total, std::move(t11));
                    frame.line = 34;
                    t9 = rt::load_name(ns, M, S_n);
                    t10 = rt::load_name(ns, M, S_limit);
                    t11 = rt::compare(rt::CmpOp::Eq, t9.get(), t10.get());
                    t10 = Ref{};
                    t9 = Ref{};
                    t12 = rt::truth_ref(t11.get());
                    t11 = Ref{};
                    if (rt::test(t12)) {
                        frame.line = 35;
                        t9 = rt::load_name(ns, M, S_row);
                        t10 = rt::inplace(rt::BinOp::Add, t9.get(), Obj::small(1));
                        t9 = Ref{};
                        rt::store_name(ns, S_row, std::move(t10));
                    }
                }
            }
            frame.line = 36;
            t5 = rt::load_name(ns, M, S_inside);
            t6 = rt::load_name(ns, M, S_row);
            t7 = rt::inplace(rt::BinOp::Add, t5.get(), t6.get());
            t6 = Ref{};
            t5 = Ref{};
            rt::store_name(ns, S_inside, std::move(t7));
            frame.line = 37;
            t5 = rt::load_name(ns, M, S_print);
            t6 = rt::load_name(ns, M, S_y);
            t7 = rt::load_name(ns, M, S_row);
            t8 = rt::invoke(t5.get(), {t6.get(), t7.get()});
            t7 = Ref{};
            t6 = Ref{};
            t5 = Ref{};
            t8 = Ref{};
        }
    }
    frame.line = 38;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::load_name(ns, M, S_inside);
    t3 = rt::load_name(ns, M, S_total);
    t4 = rt::invoke(t1.get(), {K_1, t2.get(), K_2, t3.get()});
    t3 = Ref{};
    t2 = Ref{};
    t1 = Ref{};
    t4 = Ref{};
    return rt::none_ref();
}

// function escape_time.__annotate__  (mandelbrot.py:7)
static Ref f_escape_time_annotate(rt::PyFunction* fn, rt::Args args) {
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format0;
    Ref _ann1;
    rt::bind(fn, args, {&_format0});
    rt::FrameGuard frame(code_escape_time_annotate, M, _format0, _ann1);
    rt::StackValues stack_values(_ann1, _format0);
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 7;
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
    rt::setitem(t2.get(), K_3, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_4, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_5, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_6, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function escape_time  (mandelbrot.py:7)
static Ref f_escape_time(rt::PyFunction* fn, rt::Args args) {
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref cr;
    Ref ci;
    Ref limit;
    Ref zr;
    Ref zi;
    Ref n;
    Ref zr2;
    Ref zi2;
    rt::bind(fn, args, {&cr, &ci, &limit});
    rt::FrameGuard frame(code_escape_time, M, cr, ci, limit, zr, zi, n, zr2, zi2);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7;
    frame.line = 8;
    zr = Ref::share(Obj::small(0));
    frame.line = 9;
    zi = Ref::share(Obj::small(0));
    frame.line = 10;
    n = Ref::share(Obj::small(0));
    frame.line = 11;
    for (;; BELLA_LOOK()) {
        frame.line = 11;
        t1 = rt::load_fast(n, "n");
        t2 = rt::load_fast(limit, "limit");
        t3 = rt::compare(rt::CmpOp::Lt, t1.get(), t2.get());
        t2 = Ref{};
        t1 = Ref{};
        t4 = rt::truth_ref(t3.get());
        t3 = Ref{};
        if (rt::test(t4)) {
            frame.line = 12;
            t1 = rt::load_fast(zr, "zr");
            t2 = rt::load_fast(zr, "zr");
            t3 = rt::binary(rt::BinOp::Mul, t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            t4 = rt::binary(rt::BinOp::FloorDiv, t3.get(), Obj::small(4096));
            t3 = Ref{};
            zr2 = std::move(t4);
            frame.line = 13;
            t1 = rt::load_fast(zi, "zi");
            t2 = rt::load_fast(zi, "zi");
            t3 = rt::binary(rt::BinOp::Mul, t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            t4 = rt::binary(rt::BinOp::FloorDiv, t3.get(), Obj::small(4096));
            t3 = Ref{};
            zi2 = std::move(t4);
            frame.line = 14;
            t1 = rt::load_fast(zr2, "zr2");
            t2 = rt::load_fast(zi2, "zi2");
            t3 = rt::binary(rt::BinOp::Add, t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            t4 = rt::compare(rt::CmpOp::Gt, t3.get(), Obj::small(16384));
            t3 = Ref{};
            t5 = rt::truth_ref(t4.get());
            t4 = Ref{};
            if (rt::test(t5)) {
                frame.line = 15;
                t1 = rt::load_fast(n, "n");
                return std::move(t1);
            }
            frame.line = 16;
            t1 = rt::load_fast(zr, "zr");
            t2 = rt::binary(rt::BinOp::Mul, Obj::small(2), t1.get());
            t1 = Ref{};
            t3 = rt::load_fast(zi, "zi");
            t4 = rt::binary(rt::BinOp::Mul, t2.get(), t3.get());
            t3 = Ref{};
            t2 = Ref{};
            t5 = rt::binary(rt::BinOp::FloorDiv, t4.get(), Obj::small(4096));
            t4 = Ref{};
            t6 = rt::load_fast(ci, "ci");
            t7 = rt::binary(rt::BinOp::Add, t5.get(), t6.get());
            t6 = Ref{};
            t5 = Ref{};
            zi = std::move(t7);
            frame.line = 17;
            t1 = rt::load_fast(zr2, "zr2");
            t2 = rt::load_fast(zi2, "zi2");
            t3 = rt::binary(rt::BinOp::Sub, t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            t4 = rt::load_fast(cr, "cr");
            t5 = rt::binary(rt::BinOp::Add, t3.get(), t4.get());
            t4 = Ref{};
            t3 = Ref{};
            zr = std::move(t5);
            frame.line = 18;
            t1 = rt::load_fast(n, "n");
            t2 = rt::inplace(rt::BinOp::Add, t1.get(), Obj::small(1));
            t1 = Ref{};
            n = std::move(t2);
        } else {
            break;
        }
    }
    frame.line = 19;
    t1 = rt::load_fast(limit, "limit");
    return std::move(t1);
}

}  // namespace bella::m_main
