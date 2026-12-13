"""Run simple per-item operations on long inputs.

Most other tests use short inputs.  These tests are also part of the PGO
training set (see test.libregrtest.pgo): compilers estimate the number of
iterations of each loop from the profile and do not vectorize loops which
only ran for a few iterations.
"""

import array
import operator
import unittest

REPEAT = 256          # Length multiplier of the long inputs.
LOOPS = 200           # Long calls have to outweigh the short calls made by
                      # the other tests.


class LongInputsTest(unittest.TestCase):

    def check(self, func, *chunks):
        # func() handles items independently, so calling it on a repeated
        # chunk has to repeat the result.
        expected = func(*chunks) * REPEAT
        args = [chunk * REPEAT for chunk in chunks]
        for _ in range(LOOPS):
            result = func(*args)
        self.assertEqual(result, expected)

    def check_count(self, chunk, item):
        long = chunk * REPEAT
        for _ in range(LOOPS):
            result = long.count(item)
        self.assertEqual(result, chunk.count(item) * REPEAT)

    def test_str(self):
        ascii = 'Hello, World 42\n'
        for s in ascii, ascii + '\xe9', ascii + '€', ascii + '\U0001f600':
            with self.subTest(s=s):
                self.check(lambda s: s.replace('l', 'L'), s)
                self.check(lambda s: s.replace('l', '\xe8'), s)
                self.check(lambda s: s.replace('l', '₭'), s)
                self.check(lambda s: s.replace('l', '\U0001f601'), s)
                self.check_count(s, 'l')
                self.check(lambda s: s[::1], s)
                self.check(lambda s: [c for c in s.splitlines()], s + '\n')
                for encoding in ('utf-8', 'utf-16-le', 'utf-16-be',
                                 'utf-32-le', 'utf-32-be'):
                    self.check(lambda s: s.encode(encoding), s)
                    self.check(lambda b: b.decode(encoding), s.encode(encoding))
        for s in ascii, ascii + '\xe9':
            self.check(lambda s: s.encode('latin-1'), s)
            self.check(lambda b: b.decode('latin-1'), s.encode('latin-1'))
        # Widen and narrow the storage.
        for narrow in ascii, ascii + '\xe9', ascii + '€':
            for c in '\xe8', '₭', '\U0001f601':
                long = narrow * REPEAT
                for _ in range(LOOPS):
                    wide = long + c
                    result = wide[:-1]
                self.assertEqual(wide[-1], c)
                self.assertEqual(result, long)

    def test_bytes(self):
        chunk = b'Hello, World 42\n'
        for b in chunk, bytearray(chunk):
            with self.subTest(type=type(b)):
                self.check(lambda b: b.upper(), b)
                self.check(lambda b: b.lower(), b)
                self.check(lambda b: b.swapcase(), b)
                self.check(lambda b: b.replace(b'l', b'L'), b)
                self.check_count(b, b'l')
                self.check(lambda b: b[::2], b)
                self.check(lambda b: b.translate(bytes(range(256))), b)
        self.check(lambda b: [x for x in memoryview(b)[::2]], chunk)
        self.check(lambda b: b.hex(), chunk)
        self.check(bytes.fromhex, chunk.hex())

    def test_array(self):
        def byteswap(a):
            a.byteswap()
            return a
        for typecode in 'bhiqfd':
            with self.subTest(typecode=typecode):
                a = array.array(typecode, range(16))
                for _ in range(LOOPS):
                    long = a * REPEAT
                    long.byteswap()
                swapped = array.array(typecode, a)
                swapped.byteswap()
                self.assertEqual(long.tobytes(), swapped.tobytes() * REPEAT)

    def test_int(self):
        # 2**120 is four or eight digits, without carry between the chunks.
        nbits = 120
        mask = (1 << nbits) - 1
        x = 0x123456789abcdef0fedcba98765432
        y = 0x0fedcba9876543210123456789abcd
        ones = sum(1 << (nbits * i) for i in range(REPEAT))
        a, b = x * ones, y * ones
        for op in operator.and_, operator.or_, operator.xor, operator.add, operator.sub:
            with self.subTest(op=op):
                for _ in range(LOOPS):
                    result = op(a, b)
                self.assertEqual(result, op(x, y) * ones)
                for _ in range(LOOPS):
                    result = op(-a, b)
                    result = op(a, -b)
                    result = op(-a, -b)
                self.assertEqual(result & mask, op(-x, -y) & mask)
        for _ in range(LOOPS):
            self.assertEqual((a << 7) >> 7, a)
            self.assertEqual(~~a, a)
            self.assertEqual(int.from_bytes(a.to_bytes(nbits // 8 * REPEAT)), a)

    def test_list(self):
        chunk = [object() for _ in range(16)]
        self.check(lambda a: a[:], chunk)
        self.check(lambda a: a + [], chunk)
        self.check(lambda a: list(tuple(a)), chunk)
        self.check(lambda a: a[::2], chunk)
        self.check(lambda a: list(dict.fromkeys(range(len(a)), None).values()),
                   chunk)
        a = chunk * REPEAT
        for _ in range(LOOPS):
            a.reverse()
        self.assertEqual(a, chunk * REPEAT)


if __name__ == '__main__':
    unittest.main()
