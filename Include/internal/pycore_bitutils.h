/* Bit and bytes utilities.

   Bytes swap functions, reverse order of bytes:

   - _Py_bswap16(uint16_t)
   - _Py_bswap32(uint32_t)
   - _Py_bswap64(uint64_t)
*/

#ifndef Py_INTERNAL_BITUTILS_H
#define Py_INTERNAL_BITUTILS_H
#ifdef __cplusplus
extern "C" {
#endif

#ifndef Py_BUILD_CORE
#  error "this header requires Py_BUILD_CORE define"
#endif

#if defined(__GNUC__) \
      && ((__GNUC__ >= 5) || (__GNUC__ == 4) && (__GNUC_MINOR__ >= 8))
   /* __builtin_bswap16() is available since GCC 4.8,
      __builtin_bswap32() is available since GCC 4.3,
      __builtin_bswap64() is available since GCC 4.3. */
#  define _PY_HAVE_BUILTIN_BSWAP
#endif

#ifdef _MSC_VER
#  include <intrin.h>             // _byteswap_uint64()
#endif


static inline uint16_t
_Py_bswap16(uint16_t word)
{
#if defined(_PY_HAVE_BUILTIN_BSWAP) || _Py__has_builtin(__builtin_bswap16)
    return __builtin_bswap16(word);
#elif defined(_MSC_VER)
    Py_BUILD_ASSERT(sizeof(word) == sizeof(unsigned short));
    return _byteswap_ushort(word);
#else
    // Portable implementation which doesn't rely on circular bit shift
    return ( ((word & UINT16_C(0x00FF)) << 8)
           | ((word & UINT16_C(0xFF00)) >> 8));
#endif
}

static inline uint32_t
_Py_bswap32(uint32_t word)
{
#if defined(_PY_HAVE_BUILTIN_BSWAP) || _Py__has_builtin(__builtin_bswap32)
    return __builtin_bswap32(word);
#elif defined(_MSC_VER)
    Py_BUILD_ASSERT(sizeof(word) == sizeof(unsigned long));
    return _byteswap_ulong(word);
#else
    // Portable implementation which doesn't rely on circular bit shift
    return ( ((word & UINT32_C(0x000000FF)) << 24)
           | ((word & UINT32_C(0x0000FF00)) <<  8)
           | ((word & UINT32_C(0x00FF0000)) >>  8)
           | ((word & UINT32_C(0xFF000000)) >> 24));
#endif
}

static inline uint64_t
_Py_bswap64(uint64_t word)
{
#if defined(_PY_HAVE_BUILTIN_BSWAP) || _Py__has_builtin(__builtin_bswap64)
    return __builtin_bswap64(word);
#elif defined(_MSC_VER)
    return _byteswap_uint64(word);
#else
    // Portable implementation which doesn't rely on circular bit shift
    return ( ((word & UINT64_C(0x00000000000000FF)) << 56)
           | ((word & UINT64_C(0x000000000000FF00)) << 40)
           | ((word & UINT64_C(0x0000000000FF0000)) << 24)
           | ((word & UINT64_C(0x00000000FF000000)) <<  8)
           | ((word & UINT64_C(0x000000FF00000000)) >>  8)
           | ((word & UINT64_C(0x0000FF0000000000)) >> 24)
           | ((word & UINT64_C(0x00FF000000000000)) >> 40)
           | ((word & UINT64_C(0xFF00000000000000)) >> 56));
#endif
}


// Population count: count the number of 1's in 'x'
// (number of bits set to 1), also known as the hamming weight.
//
// Implementation note. CPUID is not used, to test if x86 POPCNT instruction
// can be used, to keep the implementation simple. For example, Visual Studio
// __popcnt() is not used this reason. The clang and GCC builtin function can
// use the x86 POPCNT instruction if the target architecture has SSE4a or
// newer.
static inline int
_Py_popcount32(uint32_t x)
{
#if (defined(__clang__) || defined(__GNUC__))

#if SIZEOF_INT >= 4
    Py_BUILD_ASSERT(sizeof(x) <= sizeof(unsigned int));
    return __builtin_popcount(x);
#else
    // The C standard guarantees that unsigned long will always be big enough
    // to hold a uint32_t value without losing information.
    Py_BUILD_ASSERT(sizeof(x) <= sizeof(unsigned long));
    return __builtin_popcountl(x);
#endif

#else
    // 32-bit SWAR (SIMD Within A Register) popcount

    // Binary: 0 1 0 1 ...
    const uint32_t M1 = 0x55555555;
    // Binary: 00 11 00 11. ..
    const uint32_t M2 = 0x33333333;
    // Binary: 0000 1111 0000 1111 ...
    const uint32_t M4 = 0x0F0F0F0F;

    // Put count of each 2 bits into those 2 bits
    x = x - ((x >> 1) & M1);
    // Put count of each 4 bits into those 4 bits
    x = (x & M2) + ((x >> 2) & M2);
    // Put count of each 8 bits into those 8 bits
    x = (x + (x >> 4)) & M4;
    // Sum of the 4 byte counts.
    // Take care when considering changes to the next line. Portability and
    // correctness are delicate here, thanks to C's "integer promotions" (C99
    // §6.3.1.1p2). On machines where the `int` type has width greater than 32
    // bits, `x` will be promoted to an `int`, and following C's "usual
    // arithmetic conversions" (C99 §6.3.1.8), the multiplication will be
    // performed as a multiplication of two `unsigned int` operands. In this
    // case it's critical that we cast back to `uint32_t` in order to keep only
    // the least significant 32 bits. On machines where the `int` type has
    // width no greater than 32, the multiplication is of two 32-bit unsigned
    // integer types, and the (uint32_t) cast is a no-op. In both cases, we
    // avoid the risk of undefined behaviour due to overflow of a
    // multiplication of signed integer types.
    return (uint32_t)(x * 0x01010101U) >> 24;
#endif
}


// Return the index of the most significant 1 bit in 'x'. This is the smallest
// integer k such that x < 2**k. Equivalent to floor(log2(x)) + 1 for x != 0.
static inline int
_Py_bit_length(unsigned long x)
{
#if (defined(__clang__) || defined(__GNUC__))
    if (x != 0) {
        // __builtin_clzl() is available since GCC 3.4.
        // Undefined behavior for x == 0.
        return (int)sizeof(unsigned long) * 8 - __builtin_clzl(x);
    }
    else {
        return 0;
    }
#elif defined(_MSC_VER)
    // _BitScanReverse() is documented to search 32 bits.
    Py_BUILD_ASSERT(sizeof(unsigned long) <= 4);
    unsigned long msb;
    if (_BitScanReverse(&msb, x)) {
        return (int)msb + 1;
    }
    else {
        return 0;
    }
#else
    const int BIT_LENGTH_TABLE[32] = {
        0, 1, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 4, 4, 4, 4,
        5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5
    };
    int msb = 0;
    while (x >= 32) {
        msb += 6;
        x >>= 6;
    }
    msb += BIT_LENGTH_TABLE[x];
    return msb;
#endif
}


/* Reverse the order of items (arrays of items of itemsize bytes):

   - _Py_reverse_copy(dst, src, n, itemsize): dst[i] = src[n-1-i], the
     buffers must not overlap
   - _Py_reverse_inplace(p, n, itemsize)

   The vector work is done on blocks of _PY_REVERSE_BLOCK items with a
   constant trip count, using local copies, so that the compiler vectorizes
   it whatever the profile data say about the typical length. The last items
   are handled one by one. */

#define _PY_REVERSE_BLOCK 16

#define _PY_DEFINE_REVERSE(BITS, T) \
    static inline void \
    _Py_reverse_copy##BITS(void *dst, const void *src, Py_ssize_t n) \
    { \
        char *d = (char *)dst; \
        const char *s = (const char *)src; \
        Py_ssize_t i = 0; \
        for (; n - i >= _PY_REVERSE_BLOCK; i += _PY_REVERSE_BLOCK) { \
            T in[_PY_REVERSE_BLOCK], out[_PY_REVERSE_BLOCK]; \
            memcpy(in, s + (n - i - _PY_REVERSE_BLOCK) * sizeof(T), \
                   sizeof(in)); \
            for (int j = 0; j < _PY_REVERSE_BLOCK; j++) { \
                out[j] = in[_PY_REVERSE_BLOCK - 1 - j]; \
            } \
            memcpy(d + i * sizeof(T), out, sizeof(out)); \
        } \
        for (; i < n; i++) { \
            memcpy(d + i * sizeof(T), s + (n - 1 - i) * sizeof(T), \
                   sizeof(T)); \
        } \
    } \
    \
    static inline void \
    _Py_reverse_inplace##BITS(void *p, Py_ssize_t n) \
    { \
        char *b = (char *)p; \
        Py_ssize_t lo = 0, hi = n;  /* items [lo, hi) are not swapped yet */ \
        for (; hi - lo >= 2 * _PY_REVERSE_BLOCK; \
             lo += _PY_REVERSE_BLOCK, hi -= _PY_REVERSE_BLOCK) \
        { \
            T x[_PY_REVERSE_BLOCK], y[_PY_REVERSE_BLOCK]; \
            memcpy(x, b + lo * sizeof(T), sizeof(x)); \
            memcpy(y, b + (hi - _PY_REVERSE_BLOCK) * sizeof(T), sizeof(y)); \
            for (int j = 0; j < _PY_REVERSE_BLOCK; j++) { \
                T t = x[j]; \
                x[j] = y[_PY_REVERSE_BLOCK - 1 - j]; \
                y[_PY_REVERSE_BLOCK - 1 - j] = t; \
            } \
            memcpy(b + lo * sizeof(T), x, sizeof(x)); \
            memcpy(b + (hi - _PY_REVERSE_BLOCK) * sizeof(T), y, sizeof(y)); \
        } \
        for (; hi - lo > 1; lo++, hi--) { \
            T t; \
            memcpy(&t, b + lo * sizeof(T), sizeof(T)); \
            memcpy(b + lo * sizeof(T), b + (hi - 1) * sizeof(T), sizeof(T)); \
            memcpy(b + (hi - 1) * sizeof(T), &t, sizeof(T)); \
        } \
    }

_PY_DEFINE_REVERSE(8, uint8_t)
_PY_DEFINE_REVERSE(16, uint16_t)
_PY_DEFINE_REVERSE(32, uint32_t)
_PY_DEFINE_REVERSE(64, uint64_t)
#undef _PY_DEFINE_REVERSE

static inline void
_Py_reverse_copy(void *dst, const void *src, Py_ssize_t n, size_t itemsize)
{
    switch (itemsize) {
    case 1: _Py_reverse_copy8(dst, src, n); break;
    case 2: _Py_reverse_copy16(dst, src, n); break;
    case 4: _Py_reverse_copy32(dst, src, n); break;
    case 8: _Py_reverse_copy64(dst, src, n); break;
    default:
        for (Py_ssize_t i = 0; i < n; i++) {
            memcpy((char *)dst + i * itemsize,
                   (const char *)src + (n - 1 - i) * itemsize, itemsize);
        }
    }
}

static inline void
_Py_reverse_inplace(void *p, Py_ssize_t n, size_t itemsize)
{
    switch (itemsize) {
    case 1: _Py_reverse_inplace8(p, n); break;
    case 2: _Py_reverse_inplace16(p, n); break;
    case 4: _Py_reverse_inplace32(p, n); break;
    case 8: _Py_reverse_inplace64(p, n); break;
    default:
        for (Py_ssize_t lo = 0, hi = n - 1; lo < hi; lo++, hi--) {
            char *x = (char *)p + lo * itemsize;
            char *y = (char *)p + hi * itemsize;
            for (size_t k = 0; k < itemsize; k++) {
                char t = x[k];
                x[k] = y[k];
                y[k] = t;
            }
        }
    }
}


#ifdef __cplusplus
}
#endif
#endif /* !Py_INTERNAL_BITUTILS_H */
