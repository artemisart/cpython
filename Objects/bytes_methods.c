#include "Python.h"
#include "pycore_abstract.h"   // _PyIndex_Check()
#include "pycore_bytes_methods.h"

/* A table lookup per byte cannot be vectorized.  Use range arithmetic
   instead, on blocks of BLOCK bytes with a constant trip count and no early
   exit inside the block: the compiler then vectorizes the block whatever a
   profile says about the length of the inputs.

   MSVC only vectorizes simple loops over bytes: no "|" or "&" of two
   comparisons, one range check per loop, and a conditional expression whose
   operands are unsigned char instead of arithmetic on the result of a
   comparison.  Hence the short separate loops below. */
#define BLOCK 64
#define CASE_BLOCK 32
#define IN_RANGE(c, first, count) ((unsigned char)((c) - (first)) < (count))
#define IS_UPPER(c) IN_RANGE(c, 'A', 26)
#define IS_LOWER(c) IN_RANGE(c, 'a', 26)
#define IS_ALPHA(c) IN_RANGE((c) | 0x20, 'a', 26)
#define IS_PRINTABLE(c) IN_RANGE(c, 0x20, 0x5f)

/* Loops that set bad[j] to 0 if q[j] passes the test, else to non-zero. */
#define FOR_BLOCK for (int j = 0; j < BLOCK; j++)
#define SET_BAD_UNLESS_IN_RANGE(src, first, count)                          \
    FOR_BLOCK {                                                             \
        unsigned char d = (unsigned char)((src)[j] - (first));              \
        bad[j] = d < (count) ? (unsigned char)0 : d;                        \
    }
#define CLEAR_BAD_IF_IN_RANGE(src, first, count)                            \
    FOR_BLOCK {                                                             \
        unsigned char d = (unsigned char)((src)[j] - (first));              \
        bad[j] = d < (count) ? (unsigned char)0 : bad[j];                   \
    }
/* first must not be 0 */
#define SET_BAD_IF_IN_RANGE(src, first, count)                              \
    FOR_BLOCK {                                                             \
        unsigned char c = (src)[j];                                         \
        bad[j] = IN_RANGE(c, first, count) ? c : (unsigned char)0;          \
    }
#define SET_BAD_UNLESS_ALPHA(src)                                           \
    FOR_BLOCK {                                                             \
        bad[j] = (src)[j] | 0x20;                                           \
    }                                                                       \
    SET_BAD_UNLESS_IN_RANGE(bad, 'a', 26)

/* Define NAME(p, len), which returns 1 if all of the len bytes at p pass the
   test, and 0 otherwise.  IS_GOOD(c) tests one byte, and the last argument is
   a sequence of the loops above that tests the block at q.  The last block
   overlaps the previous one if len is not a multiple of BLOCK. */
#define DEFINE_ALL(NAME, IS_GOOD, TEST_BLOCK)                               \
static int                                                                  \
NAME(const unsigned char *p, Py_ssize_t len)                                \
{                                                                           \
    if (len < BLOCK) {                                                      \
        for (Py_ssize_t i = 0; i < len; i++) {                              \
            if (!IS_GOOD(p[i])) {                                           \
                return 0;                                                   \
            }                                                               \
        }                                                                   \
        return 1;                                                           \
    }                                                                       \
    for (Py_ssize_t i = 0; i < len; i += BLOCK) {                           \
        const unsigned char *q = p + (len - i >= BLOCK ? i : len - BLOCK);  \
        unsigned char bad[BLOCK], any_bad = 0;                              \
        TEST_BLOCK                                                          \
        FOR_BLOCK {                                                         \
            any_bad |= bad[j];                                              \
        }                                                                   \
        if (any_bad) {                                                      \
            return 0;                                                       \
        }                                                                   \
    }                                                                       \
    return 1;                                                               \
}

#define IS_NOT_UPPER(c) (!Py_ISUPPER(c))
#define IS_NOT_LOWER(c) (!Py_ISLOWER(c))

DEFINE_ALL(all_space, Py_ISSPACE,
           SET_BAD_UNLESS_IN_RANGE(q, '\t', 5)
           CLEAR_BAD_IF_IN_RANGE(q, ' ', 1))
DEFINE_ALL(all_alpha, Py_ISALPHA,
           SET_BAD_UNLESS_ALPHA(q))
DEFINE_ALL(all_alnum, Py_ISALNUM,
           SET_BAD_UNLESS_ALPHA(q)
           CLEAR_BAD_IF_IN_RANGE(q, '0', 10))
DEFINE_ALL(all_digit, Py_ISDIGIT,
           SET_BAD_UNLESS_IN_RANGE(q, '0', 10))
DEFINE_ALL(all_printable, IS_PRINTABLE,
           SET_BAD_UNLESS_IN_RANGE(q, 0x20, 0x5f))
DEFINE_ALL(none_upper, IS_NOT_UPPER,
           SET_BAD_IF_IN_RANGE(q, 'A', 26))
DEFINE_ALL(none_lower, IS_NOT_LOWER,
           SET_BAD_IF_IN_RANGE(q, 'a', 26))

PyDoc_STRVAR_shared(_Py_isspace__doc__,
"B.isspace() -> bool\n\
\n\
Return True if all characters in B are whitespace\n\
and there is at least one character in B, False otherwise.");

PyObject*
_Py_bytes_isspace(const char *cptr, Py_ssize_t len)
{
    const unsigned char *p
        = (const unsigned char *) cptr;

    /* Shortcut for single character strings */
    if (len == 1 && Py_ISSPACE(*p))
        Py_RETURN_TRUE;

    /* Special case for empty strings */
    if (len == 0)
        Py_RETURN_FALSE;

    return PyBool_FromLong(all_space(p, len));
}


PyDoc_STRVAR_shared(_Py_isalpha__doc__,
"B.isalpha() -> bool\n\
\n\
Return True if all characters in B are alphabetic\n\
and there is at least one character in B, False otherwise.");

PyObject*
_Py_bytes_isalpha(const char *cptr, Py_ssize_t len)
{
    const unsigned char *p
        = (const unsigned char *) cptr;

    /* Shortcut for single character strings */
    if (len == 1 && Py_ISALPHA(*p))
        Py_RETURN_TRUE;

    /* Special case for empty strings */
    if (len == 0)
        Py_RETURN_FALSE;

    return PyBool_FromLong(all_alpha(p, len));
}


PyDoc_STRVAR_shared(_Py_isalnum__doc__,
"B.isalnum() -> bool\n\
\n\
Return True if all characters in B are alphanumeric\n\
and there is at least one character in B, False otherwise.");

PyObject*
_Py_bytes_isalnum(const char *cptr, Py_ssize_t len)
{
    const unsigned char *p
        = (const unsigned char *) cptr;

    /* Shortcut for single character strings */
    if (len == 1 && Py_ISALNUM(*p))
        Py_RETURN_TRUE;

    /* Special case for empty strings */
    if (len == 0)
        Py_RETURN_FALSE;

    return PyBool_FromLong(all_alnum(p, len));
}


PyDoc_STRVAR_shared(_Py_isdigit__doc__,
"B.isdigit() -> bool\n\
\n\
Return True if all characters in B are digits\n\
and there is at least one character in B, False otherwise.");

PyObject*
_Py_bytes_isdigit(const char *cptr, Py_ssize_t len)
{
    const unsigned char *p
        = (const unsigned char *) cptr;

    /* Shortcut for single character strings */
    if (len == 1 && Py_ISDIGIT(*p))
        Py_RETURN_TRUE;

    /* Special case for empty strings */
    if (len == 0)
        Py_RETURN_FALSE;

    return PyBool_FromLong(all_digit(p, len));
}


/* Only used by str.isprintable() for ASCII strings; the empty string is
   printable. */
PyObject*
_Py_bytes_isprintable(const char *cptr, Py_ssize_t len)
{
    return PyBool_FromLong(all_printable((const unsigned char *)cptr, len));
}


PyDoc_STRVAR_shared(_Py_islower__doc__,
"B.islower() -> bool\n\
\n\
Return True if all cased characters in B are lowercase and there is\n\
at least one cased character in B, False otherwise.");

PyObject*
_Py_bytes_islower(const char *cptr, Py_ssize_t len)
{
    const unsigned char *p
        = (const unsigned char *) cptr;

    /* Shortcut for single character strings */
    if (len == 1)
        return PyBool_FromLong(Py_ISLOWER(*p));

    /* Special case for empty strings */
    if (len == 0)
        Py_RETURN_FALSE;

    /* Vector scan for uppercase, then look for a lowercase character. */
    if (!none_upper(p, len))
        Py_RETURN_FALSE;
    for (const unsigned char *e = p + len; p < e; p++) {
        if (IS_LOWER(*p))
            Py_RETURN_TRUE;
    }
    Py_RETURN_FALSE;
}


PyDoc_STRVAR_shared(_Py_isupper__doc__,
"B.isupper() -> bool\n\
\n\
Return True if all cased characters in B are uppercase and there is\n\
at least one cased character in B, False otherwise.");

PyObject*
_Py_bytes_isupper(const char *cptr, Py_ssize_t len)
{
    const unsigned char *p
        = (const unsigned char *) cptr;

    /* Shortcut for single character strings */
    if (len == 1)
        return PyBool_FromLong(Py_ISUPPER(*p));

    /* Special case for empty strings */
    if (len == 0)
        Py_RETURN_FALSE;

    /* Vector scan for lowercase, then look for an uppercase character. */
    if (!none_lower(p, len))
        Py_RETURN_FALSE;
    for (const unsigned char *e = p + len; p < e; p++) {
        if (IS_UPPER(*p))
            Py_RETURN_TRUE;
    }
    Py_RETURN_FALSE;
}


PyDoc_STRVAR_shared(_Py_istitle__doc__,
"B.istitle() -> bool\n\
\n\
Return True if B is a titlecased string and there is at least one\n\
character in B, i.e. uppercase characters may only follow uncased\n\
characters and lowercase characters only cased ones. Return False\n\
otherwise.");

PyObject*
_Py_bytes_istitle(const char *cptr, Py_ssize_t len)
{
    const unsigned char *p
        = (const unsigned char *) cptr;
    const unsigned char *e;
    int cased, previous_is_cased;

    if (len == 1) {
        if (Py_ISUPPER(*p)) {
            Py_RETURN_TRUE;
        }
        Py_RETURN_FALSE;
    }

    /* Special case for empty strings */
    if (len == 0)
        Py_RETURN_FALSE;

    e = p + len;
    cased = 0;
    previous_is_cased = 0;
    for (; p < e; p++) {
        const unsigned char ch = *p;

        if (Py_ISUPPER(ch)) {
            if (previous_is_cased)
                Py_RETURN_FALSE;
            previous_is_cased = 1;
            cased = 1;
        }
        else if (Py_ISLOWER(ch)) {
            if (!previous_is_cased)
                Py_RETURN_FALSE;
            previous_is_cased = 1;
            cased = 1;
        }
        else
            previous_is_cased = 0;
    }
    return PyBool_FromLong(cased);
}


PyDoc_STRVAR_shared(_Py_lower__doc__,
"B.lower() -> copy of B\n\
\n\
Return a copy of B with all ASCII characters converted to lowercase.");

void
_Py_bytes_lower(char *result, const char *cptr, Py_ssize_t len)
{
    Py_ssize_t i = 0;

    /* Not a table lookup, so that compilers can vectorize the inner loop.
       The blocks are small because many strings are short, but with less than
       32 bytes GCC unrolls the loop completely instead. */
    for (; len - i >= CASE_BLOCK; i += CASE_BLOCK) {
        unsigned char tmp[CASE_BLOCK];
        for (int j = 0; j < CASE_BLOCK; j++) {
            unsigned char c = (unsigned char)cptr[i + j];
            tmp[j] = IS_UPPER(c) ? (unsigned char)(c + 0x20) : c;
        }
        memcpy(result + i, tmp, CASE_BLOCK);
    }
    for (; i < len; i++) {
        result[i] = Py_TOLOWER((unsigned char) cptr[i]);
    }
}


PyDoc_STRVAR_shared(_Py_upper__doc__,
"B.upper() -> copy of B\n\
\n\
Return a copy of B with all ASCII characters converted to uppercase.");

void
_Py_bytes_upper(char *result, const char *cptr, Py_ssize_t len)
{
    Py_ssize_t i = 0;

    /* Not a table lookup, so that compilers can vectorize the inner loop.
       The blocks are small because many strings are short, but with less than
       32 bytes GCC unrolls the loop completely instead. */
    for (; len - i >= CASE_BLOCK; i += CASE_BLOCK) {
        unsigned char tmp[CASE_BLOCK];
        for (int j = 0; j < CASE_BLOCK; j++) {
            unsigned char c = (unsigned char)cptr[i + j];
            tmp[j] = IS_LOWER(c) ? (unsigned char)(c - 0x20) : c;
        }
        memcpy(result + i, tmp, CASE_BLOCK);
    }
    for (; i < len; i++) {
        result[i] = Py_TOUPPER((unsigned char) cptr[i]);
    }
}


PyDoc_STRVAR_shared(_Py_title__doc__,
"B.title() -> copy of B\n\
\n\
Return a titlecased version of B, i.e. ASCII words start with\n\
uppercase characters, all remaining cased characters have lowercase.");

void
_Py_bytes_title(char *result, const char *s, Py_ssize_t len)
{
    Py_ssize_t i;
    int previous_is_cased = 0;

    for (i = 0; i < len; i++) {
        int c = Py_CHARMASK(*s++);
        if (Py_ISLOWER(c)) {
            if (!previous_is_cased)
                c = Py_TOUPPER(c);
            previous_is_cased = 1;
        } else if (Py_ISUPPER(c)) {
            if (previous_is_cased)
                c = Py_TOLOWER(c);
            previous_is_cased = 1;
        } else
            previous_is_cased = 0;
        *result++ = c;
    }
}


PyDoc_STRVAR_shared(_Py_capitalize__doc__,
"B.capitalize() -> copy of B\n\
\n\
Return a copy of B with only its first character capitalized (ASCII)\n\
and the rest lower-cased.");

void
_Py_bytes_capitalize(char *result, const char *s, Py_ssize_t len)
{
    if (len > 0) {
        *result = Py_TOUPPER(*s);
        _Py_bytes_lower(result + 1, s + 1, len - 1);
    }
}


PyDoc_STRVAR_shared(_Py_swapcase__doc__,
"B.swapcase() -> copy of B\n\
\n\
Return a copy of B with uppercase ASCII characters converted\n\
to lowercase ASCII and vice versa.");

void
_Py_bytes_swapcase(char *result, const char *s, Py_ssize_t len)
{
    Py_ssize_t i = 0;

    /* Fixed-size blocks through a local buffer are vectorized whatever a
       profile says about the length of the input and whether result and s
       overlap. */
    for (; len - i >= BLOCK; i += BLOCK) {
        unsigned char tmp[BLOCK];
        FOR_BLOCK {
            unsigned char c = (unsigned char)s[i + j];
            tmp[j] = IS_LOWER(c) ? (unsigned char)(c - 0x20) : c;
        }
        FOR_BLOCK {
            unsigned char c = (unsigned char)s[i + j];
            tmp[j] = IS_UPPER(c) ? (unsigned char)(c + 0x20) : tmp[j];
        }
        memcpy(result + i, tmp, BLOCK);
    }
    for (; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        result[i] = c ^ (IS_ALPHA(c) << 5);
    }
}


PyDoc_STRVAR_shared(_Py_maketrans__doc__,
"B.maketrans(frm, to) -> translation table\n\
\n\
Return a translation table (a bytes object of length 256) suitable\n\
for use in the bytes or bytearray translate method where each byte\n\
in frm is mapped to the byte at the same position in to.\n\
The bytes objects frm and to must be of the same length.");

PyObject *
_Py_bytes_maketrans(Py_buffer *frm, Py_buffer *to)
{
    if (frm->len != to->len) {
        PyErr_Format(PyExc_ValueError,
                     "maketrans arguments must have same length");
        return NULL;
    }
    PyBytesWriter *writer = PyBytesWriter_Create(256);
    if (!writer) {
        return NULL;
    }
    char *p = PyBytesWriter_GetData(writer);
    Py_ssize_t i;
    for (i = 0; i < 256; i++)
        p[i] = (char) i;
    for (i = 0; i < frm->len; i++) {
        p[((unsigned char *)frm->buf)[i]] = ((char *)to->buf)[i];
    }

    return PyBytesWriter_Finish(writer);
}

#define FASTSEARCH fastsearch
#define STRINGLIB_IS_UNICODE 0
#define STRINGLIB(F) stringlib_##F
#define STRINGLIB_CHAR char
#define STRINGLIB_SIZEOF_CHAR 1
#define STRINGLIB_FAST_MEMCHR memchr

#include "stringlib/fastsearch.h"
#include "stringlib/count.h"
#include "stringlib/find.h"
#include "stringlib/find_max_char.h"

/*
Wraps stringlib_parse_args_finds() and additionally checks the first
argument type.

In case the first argument is a bytes-like object, sets it to subobj,
and doesn't touch the byte parameter.
In case it is an integer in range(0, 256), writes the integer value
to byte, and sets subobj to NULL.

The other parameters are similar to those of
stringlib_parse_args_finds().
*/

Py_LOCAL_INLINE(int)
parse_args_finds_byte(const char *function_name, PyObject **subobj, char *byte)
{
    if (PyObject_CheckBuffer(*subobj)) {
        return 1;
    }

    if (!_PyIndex_Check(*subobj)) {
        PyErr_Format(PyExc_TypeError,
                     "argument should be integer or bytes-like object, "
                     "not '%.200s'",
                     Py_TYPE(*subobj)->tp_name);
        return 0;
    }

    Py_ssize_t ival = PyNumber_AsSsize_t(*subobj, NULL);
    if (ival == -1 && PyErr_Occurred()) {
        return 0;
    }
    if (ival < 0 || ival > 255) {
        PyErr_SetString(PyExc_ValueError, "byte must be in range(0, 256)");
        return 0;
    }

    *subobj = NULL;
    *byte = (char)ival;
    return 1;
}

/* helper macro to fixup start/end slice values */
#define ADJUST_INDICES(start, end, len) \
    do {                                \
        if (end > len) {                \
            end = len;                  \
        }                               \
        else if (end < 0) {             \
            end += len;                 \
            if (end < 0) {              \
                end = 0;                \
            }                           \
        }                               \
        if (start < 0) {                \
            start += len;               \
            if (start < 0) {            \
                start = 0;              \
            }                           \
        }                               \
    } while (0)

Py_LOCAL_INLINE(Py_ssize_t)
find_internal(const char *str, Py_ssize_t len,
              const char *function_name, PyObject *subobj,
              Py_ssize_t start, Py_ssize_t end,
              int dir)
{
    char byte;
    Py_buffer subbuf;
    const char *sub;
    Py_ssize_t sub_len;
    Py_ssize_t res;

    if (!parse_args_finds_byte(function_name, &subobj, &byte)) {
        return -2;
    }

    if (subobj) {
        if (PyObject_GetBuffer(subobj, &subbuf, PyBUF_SIMPLE) != 0)
            return -2;

        sub = subbuf.buf;
        sub_len = subbuf.len;
    }
    else {
        sub = &byte;
        sub_len = 1;
    }

    ADJUST_INDICES(start, end, len);
    if (end - start < sub_len)
        res = -1;
    else if (sub_len == 1) {
        if (dir > 0)
            res = stringlib_find_char(
                str + start, end - start,
                *sub);
        else
            res = stringlib_rfind_char(
                str + start, end - start,
                *sub);
        if (res >= 0)
            res += start;
    }
    else {
        if (dir > 0)
            res = stringlib_find_slice(
                str, len,
                sub, sub_len, start, end);
        else
            res = stringlib_rfind_slice(
                str, len,
                sub, sub_len, start, end);
    }

    if (subobj)
        PyBuffer_Release(&subbuf);

    return res;
}

PyObject *
_Py_bytes_find(const char *str, Py_ssize_t len, PyObject *sub,
               Py_ssize_t start, Py_ssize_t end)
{
    Py_ssize_t result = find_internal(str, len, "find", sub, start, end, +1);
    if (result == -2)
        return NULL;
    return PyLong_FromSsize_t(result);
}

PyObject *
_Py_bytes_index(const char *str, Py_ssize_t len, PyObject *sub,
                Py_ssize_t start, Py_ssize_t end)
{
    Py_ssize_t result = find_internal(str, len, "index", sub, start, end, +1);
    if (result == -2)
        return NULL;
    if (result == -1) {
        PyErr_SetString(PyExc_ValueError,
                        "subsection not found");
        return NULL;
    }
    return PyLong_FromSsize_t(result);
}

PyObject *
_Py_bytes_rfind(const char *str, Py_ssize_t len, PyObject *sub,
                Py_ssize_t start, Py_ssize_t end)
{
    Py_ssize_t result = find_internal(str, len, "rfind", sub, start, end, -1);
    if (result == -2)
        return NULL;
    return PyLong_FromSsize_t(result);
}

PyObject *
_Py_bytes_rindex(const char *str, Py_ssize_t len, PyObject *sub,
                 Py_ssize_t start, Py_ssize_t end)
{
    Py_ssize_t result = find_internal(str, len, "rindex", sub, start, end, -1);
    if (result == -2)
        return NULL;
    if (result == -1) {
        PyErr_SetString(PyExc_ValueError,
                        "subsection not found");
        return NULL;
    }
    return PyLong_FromSsize_t(result);
}

PyObject *
_Py_bytes_count(const char *str, Py_ssize_t len, PyObject *sub_obj,
                Py_ssize_t start, Py_ssize_t end)
{
    const char *sub;
    Py_ssize_t sub_len;
    char byte;

    Py_buffer vsub;
    PyObject *count_obj;

    if (!parse_args_finds_byte("count", &sub_obj, &byte)) {
        return NULL;
    }

    if (sub_obj) {
        if (PyObject_GetBuffer(sub_obj, &vsub, PyBUF_SIMPLE) != 0)
            return NULL;

        sub = vsub.buf;
        sub_len = vsub.len;
    }
    else {
        sub = &byte;
        sub_len = 1;
    }

    ADJUST_INDICES(start, end, len);

    count_obj = PyLong_FromSsize_t(
        stringlib_count(str + start, end - start, sub, sub_len, PY_SSIZE_T_MAX)
        );

    if (sub_obj)
        PyBuffer_Release(&vsub);

    return count_obj;
}

int
_Py_bytes_contains(const char *str, Py_ssize_t len, PyObject *arg)
{
    Py_ssize_t ival = PyNumber_AsSsize_t(arg, NULL);
    if (ival == -1 && PyErr_Occurred()) {
        Py_buffer varg;
        Py_ssize_t pos;
        PyErr_Clear();
        if (PyObject_GetBuffer(arg, &varg, PyBUF_SIMPLE) != 0)
            return -1;
        pos = stringlib_find(str, len,
                             varg.buf, varg.len, 0);
        PyBuffer_Release(&varg);
        return pos >= 0;
    }
    if (ival < 0 || ival >= 256) {
        PyErr_SetString(PyExc_ValueError, "byte must be in range(0, 256)");
        return -1;
    }

    return memchr(str, (int) ival, len) != NULL;
}


/* Matches the end (direction >= 0) or start (direction < 0) of the buffer
 * against substr, using the start and end arguments. Returns
 * -1 on error, 0 if not found and 1 if found.
 */
static int
tailmatch(const char *str, Py_ssize_t len, PyObject *substr,
          Py_ssize_t start, Py_ssize_t end, int direction)
{
    Py_buffer sub_view = {NULL, NULL};
    const char *sub;
    Py_ssize_t slen;

    if (PyBytes_Check(substr)) {
        sub = PyBytes_AS_STRING(substr);
        slen = PyBytes_GET_SIZE(substr);
    }
    else {
        if (PyObject_GetBuffer(substr, &sub_view, PyBUF_SIMPLE) != 0)
            return -1;
        sub = sub_view.buf;
        slen = sub_view.len;
    }

    ADJUST_INDICES(start, end, len);

    if (direction < 0) {
        /* startswith */
        if (start > len - slen)
            goto notfound;
    } else {
        /* endswith */
        if (end - start < slen || start > len)
            goto notfound;

        if (end - slen > start)
            start = end - slen;
    }
    if (end - start < slen)
        goto notfound;
    if (memcmp(str + start, sub, slen) != 0)
        goto notfound;

    PyBuffer_Release(&sub_view);
    return 1;

notfound:
    PyBuffer_Release(&sub_view);
    return 0;
}

static PyObject *
_Py_bytes_tailmatch(const char *str, Py_ssize_t len,
                    const char *function_name, PyObject *subobj,
                    Py_ssize_t start, Py_ssize_t end,
                    int direction)
{
    if (PyTuple_Check(subobj)) {
        Py_ssize_t i;
        for (i = 0; i < PyTuple_GET_SIZE(subobj); i++) {
            PyObject *item = PyTuple_GET_ITEM(subobj, i);
            int result = tailmatch(str, len, item, start, end, direction);
            if (result < 0) {
                return NULL;
            }
            else if (result) {
                Py_RETURN_TRUE;
            }
        }
        Py_RETURN_FALSE;
    }
    int result = tailmatch(str, len, subobj, start, end, direction);
    if (result == -1) {
        if (PyErr_ExceptionMatches(PyExc_TypeError)) {
            PyErr_Format(PyExc_TypeError,
                         "%s first arg must be bytes or a tuple of bytes, "
                         "not %s",
                         function_name, Py_TYPE(subobj)->tp_name);
        }
        return NULL;
    }
    return PyBool_FromLong(result);
}

PyObject *
_Py_bytes_startswith(const char *str, Py_ssize_t len, PyObject *subobj,
                     Py_ssize_t start, Py_ssize_t end)
{
    return _Py_bytes_tailmatch(str, len, "startswith", subobj, start, end, -1);
}

PyObject *
_Py_bytes_endswith(const char *str, Py_ssize_t len, PyObject *subobj,
                   Py_ssize_t start, Py_ssize_t end)
{
    return _Py_bytes_tailmatch(str, len, "endswith", subobj, start, end, +1);
}

PyDoc_STRVAR_shared(_Py_isascii__doc__,
"B.isascii() -> bool\n\
\n\
Return True if B is empty or all characters in B are ASCII,\n\
False otherwise.");

PyObject*
_Py_bytes_isascii(const char *cptr, Py_ssize_t len)
{
    const char *p = cptr;
    const char *end = p + len;
    Py_ssize_t max_char = stringlib_find_max_char(cptr, end);
    if (max_char > 127) {
        Py_RETURN_FALSE;
    }
    Py_RETURN_TRUE;
}

/* Count the bytes that repr() has to quote or escape.  The block loop has a
   constant trip count, so that the compiler vectorizes it. */
#define REPR_BLOCK 64

typedef struct {
    Py_ssize_t squotes, dquotes, backslashes, controls, whitespace;
} repr_counts;

static inline Py_ALWAYS_INLINE void
repr_count_block(const unsigned char *s, int n, repr_counts *counts)
{
    /* The counters cannot overflow: n <= REPR_BLOCK < 256 */
    unsigned char sq = 0, dq = 0, bs = 0, ctl = 0, ws = 0;
    for (int i = 0; i < n; i++) {
        unsigned char c = s[i];
        sq += (c == '\'');
        dq += (c == '"');
        bs += (c == '\\');
        ctl += (c < ' ') | (c >= 0x7f);
        ws += (c == '\t') | (c == '\n') | (c == '\r');
    }
    counts->squotes += sq;
    counts->dquotes += dq;
    counts->backslashes += bs;
    counts->controls += ctl;
    counts->whitespace += ws;
}

/* Return 1 if repr() copies all of the n bytes at s, a multiple of 8, as they
   are.  Works on 8 bytes at a time: a high bit is set in the result if one of
   the bytes is at least 0x7f, less than ' ', or equal to a quote or a
   backslash.  This is much faster than counting them if the compiler does not
   vectorize repr_count_block(), or for short strings. */
static inline Py_ALWAYS_INLINE int
repr_is_plain(const unsigned char *s, int n)
{
    const uint64_t ones = 0x0101010101010101ULL;
    uint64_t found = 0;
    for (int i = 0; i < n; i += 8) {
        uint64_t w;
        memcpy(&w, s + i, 8);
        found |= w | (w + ones) | (w - ' ' * ones)
                 | ((w ^ '\'' * ones) - ones)
                 | ((w ^ '"' * ones) - ones)
                 | ((w ^ '\\' * ones) - ones);
    }
    return !(found & 0x80 * ones);
}

/* Return size + the length of the repr() of an ASCII string or of a bytes
   object, without the quotes.  Set *squotes and *dquotes to the number of
   quote characters.  Return -1 if the result does not fit in Py_ssize_t. */
Py_ssize_t
_Py_bytes_repr_size(const char *data, Py_ssize_t len, Py_ssize_t size,
                    Py_ssize_t *squotes, Py_ssize_t *dquotes)
{
    const unsigned char *s = (const unsigned char *)data;
    repr_counts counts = {0};
    Py_ssize_t i = 0;
    for (; len - i >= REPR_BLOCK; i += REPR_BLOCK) {
        if (!repr_is_plain(s + i, REPR_BLOCK)) {
            repr_count_block(s + i, REPR_BLOCK, &counts);
        }
    }
    while (len - i >= 8 && repr_is_plain(s + i, 8)) {
        i += 8;
    }
    repr_count_block(s + i, (int)(len - i), &counts);
    *squotes = counts.squotes;
    *dquotes = counts.dquotes;

    /* A byte takes 1 character, 2 for \\ \t \n \r and 4 for \xHH. */
    Py_ssize_t n2 = counts.backslashes + counts.whitespace;
    Py_ssize_t n4 = counts.controls - counts.whitespace;
    if (len > PY_SSIZE_T_MAX - size) {
        return -1;
    }
    size += len;
    if (n4 > (PY_SSIZE_T_MAX - size) / 3) {
        return -1;
    }
    size += 3 * n4;
    if (n2 > PY_SSIZE_T_MAX - size) {
        return -1;
    }
    return size + n2;
}
