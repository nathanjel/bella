// mandelbrot.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* S_ci = nullptr;
static const rt::Str* S_cr = nullptr;
static const rt::Str* S_escape_time = nullptr;
static const rt::Str* S_height = nullptr;
static const rt::Str* S_inside = nullptr;
static const rt::Str* S_int = nullptr;
static const rt::Str* S_limit = nullptr;
static const rt::Str* S_n = nullptr;
static const rt::Str* S_print = nullptr;
static const rt::Str* S_range = nullptr;
static const rt::Str* S_row = nullptr;
static const rt::Str* S_total = nullptr;
static const rt::Str* S_width = nullptr;
static const rt::Str* S_x = nullptr;
static const rt::Str* S_y = nullptr;
static Obj K_1, K_2, K_3, K_4, K_5, K_6;
static rt::Layout* GLOBALS = nullptr;   // the module's globals, a cell each (made once, lives to the end)

static const rt::Code code_module{"<module>", "<module>", "mandelbrot.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_escape_time_annotate{"__annotate__", "escape_time.__annotate__", "mandelbrot.py", 7, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_escape_time{"escape_time", "escape_time", "mandelbrot.py", 7, 3, 0, 0, false, false, {"cr", "ci", "limit", "zr", "zi", "n", "zr2", "zi2"}, nullptr, true, {}, {}, 3, false, {0, 2, 4, 6, 8, 10, 12, 14}};

static Ref f_escape_time_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_escape_time(rt::PyFunction* fn, rt::Args args);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    S_ci = rt::intern("ci");
    S_cr = rt::intern("cr");
    S_escape_time = rt::intern("escape_time");
    S_height = rt::intern("height");
    S_inside = rt::intern("inside");
    S_int = rt::intern("int");
    S_limit = rt::intern("limit");
    S_n = rt::intern("n");
    S_print = rt::intern("print");
    S_range = rt::intern("range");
    S_row = rt::intern("row");
    S_total = rt::intern("total");
    S_width = rt::intern("width");
    S_x = rt::intern("x");
    S_y = rt::intern("y");
    K_1 = Obj::of(rt::intern("points inside:"));
    K_2 = Obj::of(rt::intern("total escape time:"));
    K_3 = Obj::of(rt::intern("cr"));
    K_4 = Obj::of(rt::intern("ci"));
    K_5 = Obj::of(rt::intern("limit"));
    K_6 = Obj::of(rt::intern("return"));
    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{S_escape_time, S_width, S_height, S_limit, S_total, S_inside, S_range, S_y, S_ci, S_row, S_x, S_cr, S_n, S_print, S_int});
}

// the module body of mandelbrot.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    rt::module_started(m);                     // the __name__ its functions are made under (RL-1165)
    rt::module_cells(m, GLOBALS);
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9, t10;
    frame.line = 7;
    t1 = rt::make_function(code_escape_time_annotate, f_escape_time_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_escape_time, f_escape_time, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_module_name(M, GLOBALS, 0, S_escape_time, std::move(t2));
    frame.line = 22;
    rt::store_module_name(M, GLOBALS, 1, S_width, Ref::share(Obj::small(64)));
    frame.line = 23;
    rt::store_module_name(M, GLOBALS, 2, S_height, Ref::share(Obj::small(24)));
    frame.line = 24;
    rt::store_module_name(M, GLOBALS, 3, S_limit, Ref::share(Obj::small(100)));
    frame.line = 25;
    rt::store_module_name(M, GLOBALS, 4, S_total, Ref::share(Obj::small(0)));
    frame.line = 26;
    rt::store_module_name(M, GLOBALS, 5, S_inside, Ref::share(Obj::small(0)));
    frame.line = 27;
    t1 = rt::load_module_name(M, GLOBALS, 6, S_range);
    t2 = rt::load_module_name(M, GLOBALS, 2, S_height);
    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x1, true);
    t2 = rt::iter(t1.get());
    t1 = Ref{};
    for (;; BELLA_LOOK()) {
        frame.line = 27;
        t3 = rt::for_next(t2.get());
        if (rt::is_end(t3)) {
            t2 = Ref{};
            break;
        } else {
            rt::store_module_name(M, GLOBALS, 7, S_y, std::move(t3));
            frame.line = 28;
            t3 = rt::load_module_name(M, GLOBALS, 7, S_y);
            t4 = rt::arith<rt::BinOp::Mul>(t3.get(), Obj::small(8192));
            t3 = Ref{};
            t5 = rt::load_module_name(M, GLOBALS, 2, S_height);
            t6 = rt::arith<rt::BinOp::Sub>(t5.get(), Obj::small(1));
            t5 = Ref{};
            t7 = rt::arith<rt::BinOp::FloorDiv>(t4.get(), t6.get());
            t6 = Ref{};
            t4 = Ref{};
            t8 = rt::arith<rt::BinOp::Sub>(t7.get(), Obj::small(4096));
            t7 = Ref{};
            rt::store_module_name(M, GLOBALS, 8, S_ci, std::move(t8));
            frame.line = 29;
            rt::store_module_name(M, GLOBALS, 9, S_row, Ref::share(Obj::small(0)));
            frame.line = 30;
            t3 = rt::load_module_name(M, GLOBALS, 6, S_range);
            t4 = rt::load_module_name(M, GLOBALS, 1, S_width);
            t3 = rt::invoke_moving(t3.release(), {t4.release()}, 0x1, true);
            t4 = rt::iter(t3.get());
            t3 = Ref{};
            for (;; BELLA_LOOK()) {
                frame.line = 30;
                t5 = rt::for_next(t4.get());
                if (rt::is_end(t5)) {
                    t4 = Ref{};
                    break;
                } else {
                    rt::store_module_name(M, GLOBALS, 10, S_x, std::move(t5));
                    frame.line = 31;
                    t5 = rt::load_module_name(M, GLOBALS, 10, S_x);
                    t6 = rt::arith<rt::BinOp::Mul>(t5.get(), Obj::small(12288));
                    t5 = Ref{};
                    t7 = rt::load_module_name(M, GLOBALS, 1, S_width);
                    t8 = rt::arith<rt::BinOp::Sub>(t7.get(), Obj::small(1));
                    t7 = Ref{};
                    t9 = rt::arith<rt::BinOp::FloorDiv>(t6.get(), t8.get());
                    t8 = Ref{};
                    t6 = Ref{};
                    t10 = rt::arith<rt::BinOp::Sub>(t9.get(), Obj::small(8192));
                    t9 = Ref{};
                    rt::store_module_name(M, GLOBALS, 11, S_cr, std::move(t10));
                    frame.line = 32;
                    t5 = rt::load_module_name(M, GLOBALS, 0, S_escape_time);
                    t6 = rt::load_module_name(M, GLOBALS, 11, S_cr);
                    t7 = rt::load_module_name(M, GLOBALS, 8, S_ci);
                    t8 = rt::load_module_name(M, GLOBALS, 3, S_limit);
                    t5 = rt::invoke_moving(t5.release(), {t6.release(), t7.release(), t8.release()}, 0x7, true);
                    rt::store_module_name(M, GLOBALS, 12, S_n, std::move(t5));
                    frame.line = 33;
                    t5 = rt::load_module_name(M, GLOBALS, 4, S_total);
                    t6 = rt::load_module_name(M, GLOBALS, 12, S_n);
                    t7 = rt::arith<rt::BinOp::Add, true>(t5.get(), t6.get());
                    t6 = Ref{};
                    t5 = Ref{};
                    rt::store_module_name(M, GLOBALS, 4, S_total, std::move(t7));
                    frame.line = 34;
                    t5 = rt::load_module_name(M, GLOBALS, 12, S_n);
                    t6 = rt::load_module_name(M, GLOBALS, 3, S_limit);
                    bool taken1;
                    if (rt::order_here<rt::CmpOp::Eq>(t5.get(), t6.get(), taken1)) {
                        t6 = Ref{};
                        t5 = Ref{};
                    } else {
                        t7 = rt::order<rt::CmpOp::Eq>(t5.get(), t6.get());
                        t6 = Ref{};
                        t5 = Ref{};
                        t8 = rt::truth_ref(t7.get());
                        t7 = Ref{};
                        taken1 = rt::test(t8);
                    }
                    if (taken1) {
                        frame.line = 35;
                        t5 = rt::load_module_name(M, GLOBALS, 9, S_row);
                        t6 = rt::arith<rt::BinOp::Add, true>(t5.get(), Obj::small(1));
                        t5 = Ref{};
                        rt::store_module_name(M, GLOBALS, 9, S_row, std::move(t6));
                    }
                }
            }
            frame.line = 36;
            t3 = rt::load_module_name(M, GLOBALS, 5, S_inside);
            t4 = rt::load_module_name(M, GLOBALS, 9, S_row);
            t5 = rt::arith<rt::BinOp::Add, true>(t3.get(), t4.get());
            t4 = Ref{};
            t3 = Ref{};
            rt::store_module_name(M, GLOBALS, 5, S_inside, std::move(t5));
            frame.line = 37;
            t3 = rt::load_module_name(M, GLOBALS, 13, S_print);
            t4 = rt::load_module_name(M, GLOBALS, 7, S_y);
            t5 = rt::load_module_name(M, GLOBALS, 9, S_row);
            t3 = rt::invoke_moving(t3.release(), {t4.release(), t5.release()}, 0x3, true);
            t3 = Ref{};
        }
    }
    frame.line = 38;
    t1 = rt::load_module_name(M, GLOBALS, 13, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 5, S_inside);
    t3 = rt::load_module_name(M, GLOBALS, 4, S_total);
    t1 = rt::invoke_moving(t1.release(), {K_1, t2.release(), K_2, t3.release()}, 0xa, true);
    t1 = Ref{};
    return rt::none_ref();
}

// function escape_time.__annotate__  (mandelbrot.py:7)
static Ref f_escape_time_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_escape_time_annotate, fn, args);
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
    t1 = rt::load_global(M, GLOBALS, 14, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_3, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 14, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_4, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 14, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_5, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 14, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_6, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function escape_time  (mandelbrot.py:7)
static Ref f_escape_time(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_escape_time, fn, args);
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
        bool taken1;
        if (rt::order_here<rt::CmpOp::Lt>(t1.get(), t2.get(), taken1)) {
            t2 = Ref{};
            t1 = Ref{};
        } else {
            t3 = rt::order<rt::CmpOp::Lt>(t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            t4 = rt::truth_ref(t3.get());
            t3 = Ref{};
            taken1 = rt::test(t4);
        }
        if (taken1) {
            frame.line = 12;
            t1 = rt::load_fast(zr, "zr");
            t2 = rt::load_fast(zr, "zr");
            t3 = rt::arith<rt::BinOp::Mul>(t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            t4 = rt::arith<rt::BinOp::FloorDiv>(t3.get(), Obj::small(4096));
            t3 = Ref{};
            zr2 = std::move(t4);
            frame.line = 13;
            t1 = rt::load_fast(zi, "zi");
            t2 = rt::load_fast(zi, "zi");
            t3 = rt::arith<rt::BinOp::Mul>(t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            t4 = rt::arith<rt::BinOp::FloorDiv>(t3.get(), Obj::small(4096));
            t3 = Ref{};
            zi2 = std::move(t4);
            frame.line = 14;
            t1 = rt::load_fast(zr2, "zr2");
            t2 = rt::load_fast(zi2, "zi2");
            t3 = rt::arith<rt::BinOp::Add>(t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            bool taken2;
            if (rt::order_here<rt::CmpOp::Gt>(t3.get(), Obj::small(16384), taken2)) {
                t3 = Ref{};
            } else {
                t4 = rt::order<rt::CmpOp::Gt>(t3.get(), Obj::small(16384));
                t3 = Ref{};
                t5 = rt::truth_ref(t4.get());
                t4 = Ref{};
                taken2 = rt::test(t5);
            }
            if (taken2) {
                frame.line = 15;
                t1 = rt::load_fast(n, "n");
                return std::move(t1);
            }
            frame.line = 16;
            t1 = rt::load_fast(zr, "zr");
            t2 = rt::arith<rt::BinOp::Mul>(Obj::small(2), t1.get());
            t1 = Ref{};
            t3 = rt::load_fast(zi, "zi");
            t4 = rt::arith<rt::BinOp::Mul>(t2.get(), t3.get());
            t3 = Ref{};
            t2 = Ref{};
            t5 = rt::arith<rt::BinOp::FloorDiv>(t4.get(), Obj::small(4096));
            t4 = Ref{};
            t6 = rt::load_fast(ci, "ci");
            t7 = rt::arith<rt::BinOp::Add>(t5.get(), t6.get());
            t6 = Ref{};
            t5 = Ref{};
            zi = std::move(t7);
            frame.line = 17;
            t1 = rt::load_fast(zr2, "zr2");
            t2 = rt::load_fast(zi2, "zi2");
            t3 = rt::arith<rt::BinOp::Sub>(t1.get(), t2.get());
            t2 = Ref{};
            t1 = Ref{};
            t4 = rt::load_fast(cr, "cr");
            t5 = rt::arith<rt::BinOp::Add>(t3.get(), t4.get());
            t4 = Ref{};
            t3 = Ref{};
            zr = std::move(t5);
            frame.line = 18;
            t1 = rt::load_fast(n, "n");
            t2 = rt::arith<rt::BinOp::Add, true>(t1.get(), Obj::small(1));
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
