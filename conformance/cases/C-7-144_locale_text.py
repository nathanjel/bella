# clause: C-7-144
# spec: section 7
# status: P1
# source: dialect specification section 7, Modules/_localemodule.c, Objects/unicodeobject.c (unicode_decode_locale), Python/fileutils.c (decode_current_locale)
"""The text the C library hands the `locale` functions is decoded by the current locale and strictly, as CPython's
PyUnicode_DecodeLocale decodes it: under the C locale a byte outside ASCII raises UnicodeDecodeError for the codec "locale",
and under C.UTF-8 the same bytes are text, unless they are no UTF-8. The arguments go to the C library as strict UTF-8."""
import locale
from collections.abc import Callable


def attempt(label: str, call: Callable[[], object]) -> None:
    try:
        value = call()
    except (UnicodeDecodeError, UnicodeEncodeError) as e:
        print(label, type(e).__name__, e.encoding, ascii(e.object), e.start, e.end, e.reason)
    except locale.Error as e:
        print(label, "locale.Error", e.args)
    except (ValueError, TypeError) as e:
        print(label, type(e).__name__)
    else:
        print(label, ascii(value))


ITEMS = (locale.CODESET, locale.RADIXCHAR, locale.THOUSEP, locale.CRNCYSTR, locale.DAY_1, locale.MON_12, locale.ERA, locale.ALT_DIGITS,
         locale.YESEXPR)

for name in ("C", "C.UTF-8"):
    print(name, locale.setlocale(locale.LC_ALL, name))
    attempt("gettext:", lambda: locale.gettext("caf\xe9 \u20ac"))
    attempt("dgettext:", lambda: locale.dgettext("nodomain", "\xa3"))
    attempt("dcgettext:", lambda: locale.dcgettext("nodomain", "\u20b9", locale.LC_MESSAGES))
    attempt("gettext, ASCII:", lambda: locale.gettext("plain"))
    attempt("textdomain set:", lambda: locale.textdomain("caf\xe9"))
    attempt("textdomain query:", lambda: locale.textdomain(None))
    attempt("textdomain set back:", lambda: locale.textdomain("messages"))
    attempt("bindtextdomain set:", lambda: locale.bindtextdomain("nodomain", "/nonexistent/caf\xe9"))
    attempt("bindtextdomain query:", lambda: locale.bindtextdomain("nodomain", None))
    attempt("bindtextdomain set, bytes that are no UTF-8:", lambda: locale.bindtextdomain("nodomain", b"/nonexistent/\xff"))  # type: ignore[arg-type]
    attempt("bindtextdomain query:", lambda: locale.bindtextdomain("nodomain", None))
    attempt("bindtextdomain set back:", lambda: locale.bindtextdomain("nodomain", "/nonexistent"))
    attempt("codeset:", lambda: locale.bind_textdomain_codeset("nodomain", "ISO-8859-15"))
    attempt("localeconv:", lambda: sorted(locale.localeconv().items()))
    attempt("nl_langinfo:", lambda: [locale.nl_langinfo(item) for item in ITEMS])
    attempt("query:", lambda: locale.setlocale(locale.LC_ALL))
    attempt("getencoding:", locale.getencoding)

attempt("a lone surrogate, gettext:", lambda: locale.gettext("\udc80"))
attempt("a lone surrogate, dgettext's domain:", lambda: locale.dgettext("\udc80", "plain"))
attempt("a lone surrogate, setlocale:", lambda: locale.setlocale(locale.LC_ALL, "\udc80"))
attempt("a lone surrogate, textdomain:", lambda: locale.textdomain("\udcff"))
attempt("a lone surrogate, the codeset:", lambda: locale.bind_textdomain_codeset("nodomain", "\udc80"))
attempt("a null, setlocale:", lambda: locale.setlocale(locale.LC_ALL, "a\0b"))
attempt("a null, gettext:", lambda: locale.gettext("a\0b"))
attempt("an empty domain, bindtextdomain:", lambda: locale.bindtextdomain("", None))
attempt("an empty domain before a directory that is no path:", lambda: locale.bindtextdomain("", 5))  # type: ignore[arg-type]
attempt("a directory that is no path:", lambda: locale.bindtextdomain("nodomain", 5))  # type: ignore[arg-type]

# Change just one category. Check the original CTYPE immediately after each temporary switch.
for before, after in (("C", "C.UTF-8"), ("C.UTF-8", "C")):
    locale.setlocale(locale.LC_ALL, before)
    for category in (locale.LC_CTYPE, locale.LC_MONETARY, locale.LC_NUMERIC, locale.LC_TIME, locale.LC_MESSAGES, locale.LC_COLLATE):
        print("one", before, category, locale.setlocale(category, after))
        attempt("ordered", lambda: list(locale.localeconv().items()))
        print("ctype", locale.setlocale(locale.LC_CTYPE))
        for item in ITEMS:
            print(item, ascii(locale.nl_langinfo(item)), locale.setlocale(locale.LC_CTYPE))
        locale.setlocale(category, before)
