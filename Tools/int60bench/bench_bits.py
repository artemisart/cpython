"""Time int operations on operands of a given bit length, around the digit sizes.
Prints JSON {"op|bits": ns per operation}. Usage: python bench_bits.py [ms per sample] [samples]"""
import json, random, sys
sys.argv[1:] = sys.argv[1:] or ['0.3', '5']
import bench_int as bi
R = random.Random(3)
out = {}
for bits in 8, 20, 29, 31, 40, 50, 58, 62, 64, 96, 128, 256:
    x = R.getrandbits(bits) | 1 << (bits - 1) | 1
    y = (R.getrandbits(bits - 1) | 1 << (bits - 2) | 1)
    h = R.getrandbits(bits // 2) | 1 << (bits // 2 - 1) | 1
    for name, expr, a, b in [
        ('x + y', 'x + y', x, y), ('x - y', 'x - y', x, y), ('x + 1', 'x + 1', x, y),
        ('x * y', 'x * y', x, y), ('half * half', 'y * y', x, h), ('x // 1000', 'x // 1000', x, y),
        ('x % 1000', 'x % 1000', x, y), ('x // half', 'x // y', x, h), ('x % half', 'x % y', x, h),
        ('divmod(x, half)', 'divmod(x, y)', x, h), ('x / y', 'x / y', x, y),
        ('x & y', 'x & y', x, y), ('x ^ y', 'x ^ y', x, y), ('x << 3', 'x << 3', x, y), ('x >> 3', 'x >> 3', x, y),
        ('-x', '-x', x, y), ('x < y', 'x < y', x, y), ('x == y', 'x == y', x, x + 1 - 1), ('hash(x)', 'y(x)', x, hash),
        ('str(x)', 'y(x)', x, str), ('f-string', "f'{x}'", x, y), ('hex(x)', 'y(x)', x, hex),
        ('int(str)', 'y(x)', str(x), int), ('float(x)', 'y(x)', x, float), ('x * 1.5', 'x * 1.5', x, y), ('x + 1.5', 'x + 1.5', x, y),
        ('to_bytes', 'x.to_bytes(y)', x, bits // 8 + 1), ('from_bytes', 'y.from_bytes(x)', x.to_bytes(bits // 8 + 1), int),
        ('bit_length', 'x.bit_length()', x, y), ('bit_count', 'x.bit_count()', x, y),
        ('pow(x, 3, y)', 'pow(x, 3, y)', x, y), ('gcd', 'x(*y)', __import__('math').gcd, (x * 3, y * 3)),
        ('isqrt', 'y(x)', x, __import__('math').isqrt)]:
        out[f'{name}|{bits}'] = bi.time_expr(expr, dict(x=a, y=b))
json.dump(out, sys.stdout)
