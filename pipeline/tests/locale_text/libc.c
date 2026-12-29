// Selected only in the child, after imports and locale setup. Pass other calls through to glibc.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <langinfo.h>
#include <libintl.h>
#include <locale.h>
#include <netdb.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <wchar.h>

#define REAL(fn) ((__typeof__(&fn))dlsym(RTLD_NEXT, #fn))
#define BAD "A\xc3\xa9\xff\xc2"

static int mode(const char *name) {
    const char *selected = getenv("BELLA_TEST_LOCALE");
    return selected && !strcmp(name, selected);
}

char *setlocale(int category, const char *name) {
    if (category == LC_CTYPE) {
        if (!name && (mode("query") || mode("numeric"))) return NULL;
        if (name && mode("switch") && strcmp(name, "C")) return NULL;
        if (name && mode("restore") && !strcmp(name, "C")) return NULL;
    }
    return REAL(setlocale)(category, name);
}

struct lconv *localeconv(void) {
    static struct lconv copy;
    copy = *REAL(localeconv)();
    if (mode("numeric")) {
        copy.int_curr_symbol = copy.currency_symbol = copy.mon_decimal_point = copy.mon_thousands_sep = "x";
        copy.decimal_point = "..";
    }
    if (mode("bad") || mode("switch") || mode("restore")) copy.currency_symbol = mode("bad") ? BAD : "\xc3\xa9";
    return &copy;
}

char *nl_langinfo(nl_item n) {
    if (n == CRNCYSTR && mode("bad")) return BAD;
    if (n == CRNCYSTR && (mode("query") || mode("switch") || mode("restore"))) return "-\xc3\xa9";
    if (n == ERA && mode("strings")) return "one\0two\0\xc3\xa9\0";
    if (n == ALT_DIGITS && mode("strings")) {
        static char digits[203];
        for (int i = 0; i <= 100; ++i) digits[2*i] = '0' + i%10;
        return digits;
    }
    return REAL(nl_langinfo)(n);
}

size_t wcsftime(wchar_t *out, size_t cap, const wchar_t *fmt, const struct tm *tm) {
    if (mode("wide") && cap >= 2) {
        *out = fmt[1] == 'a' ? 0x110000 : fmt[1] == 'b' ? 0xd800 : fmt[1] == 'c' ? 0x10ffff : -1;
        out[1] = 0;
        return 1;
    }
    return REAL(wcsftime)(out, cap, fmt, tm);
}

char *strerror_r(int n, char *buf, size_t len) {
    if (mode("msg") && n) return BAD;
    return REAL(strerror_r)(n, buf, len);
}

const char *gai_strerror(int n) {
    if (mode("msg")) return BAD;
    return REAL(gai_strerror)(n);
}

int gethostbyname_r(const char *name, struct hostent *ret, char *buf, size_t len, struct hostent **result, int *err) {
    if (mode("msg")) {
        *result = NULL;
        *err = HOST_NOT_FOUND;
        return 0;
    }
    return REAL(gethostbyname_r)(name, ret, buf, len, result, err);
}

const char *hstrerror(int err) {
    if (mode("msg")) return BAD;
    return REAL(hstrerror)(err);
}

char *strsignal(int n) {
    if (mode("msg")) {
        errno = n == 4 ? EINVAL : 0;
        return n == 1 ? BAD : n == 2 ? NULL : n == 3 ? "" : "Unknown signal 5";
    }
    if (mode("gmtime")) {
        errno = n == 1 ? EACCES : 0;
        return NULL;
    }
    return REAL(strsignal)(n);
}

struct tm *gmtime_r(const time_t *stamp, struct tm *out) {
    if (mode("gmtime") && *stamp == 12345) return NULL;
    return REAL(gmtime_r)(stamp, out);
}

static char *domain_failure(void) {
    if (mode("interrupt")) {
        raise(SIGUSR1);
        errno = EINTR;
    } else {
        errno = 0;
    }
    return NULL;
}

char *textdomain(const char *name) {
    if (mode("msg") || mode("interrupt")) return domain_failure();
    return REAL(textdomain)(name);
}

char *bindtextdomain(const char *name, const char *dir) {
    if (mode("msg") || mode("interrupt")) return domain_failure();
    return REAL(bindtextdomain)(name, dir);
}
