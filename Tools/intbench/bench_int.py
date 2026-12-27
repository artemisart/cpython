"""Time int operations for operands of many sizes. Prints JSON {"op|digits": ns per operation}.

One digit is 30 bits. Size 0 means small cached ints (below 1025).
Usage: python bench_int.py [min time per sample in ms] [samples]
"""
import json, random, sys
from time import perf_counter_ns as now

MIN_NS = float(sys.argv[1] if len(sys.argv) > 1 else 1) * 1e6
SAMPLES = int(sys.argv[2] if len(sys.argv) > 2 else 5)
SIZES = [0, 1, 2, 3, 4, 6, 8, 10, 12, 16, 24, 32, 33, 40, 50, 64, 70, 100,
         150, 300, 1000, 3000, 10000]
UNROLL = 16


def number(n, seed):
    """An int of exactly n digits with random bits."""
    r = random.Random(f'{n},{seed}')
    if n == 0:
        return {0: 700, 1: 13}.get(seed, 5)
    return r.getrandbits(30 * n) | 1 << (30 * n - 1 - seed) | 1


def time_expr(expr, ns, unroll=UNROLL, setup=''):
    """Time a statement in a function, unrolled so that the loop is negligible."""
    names = ', '.join(ns)
    body = '\n'.join(['        ' + expr] * unroll)
    glob = {}
    exec(f'def f(_n, {names}):\n    {setup or "pass"}\n    for _ in range(_n):\n{body}\n', glob)
    f, args = glob['f'], tuple(ns.values())
    n = 1
    while True:
        t = now(); f(n, *args); t = now() - t
        if t >= MIN_NS:
            break
        n = max(n * 2, int(n * MIN_NS / max(t, 1000) * 1.1)) if t < MIN_NS / 2 else n * 2
    best = t
    for _ in range(SAMPLES):
        t = now(); f(n, *args); t = now() - t
        best = min(best, t)
    return best / n / unroll


def size_cases(n):
    big = 1 << (30 * n) if n else 0
    x, y = number(n, 0), number(n, 1)          # x > y, same number of digits
    half, one = number(max(n // 2, 1), 2), 12345
    c = {
        'x + y': ('x+y', x, y),
        'x - y': ('x-y', x, y),
        'x + (-y)': ('x+y', x, -y),
        'x * y': ('x*y', x, y),
        'x * x': ('x*x', x, y),
        'x * half size': ('x*y', x, half),
        'x * 1 digit': ('x*y', x, one),
        'x + 1 digit': ('x+y', x, one),
        'x // 1 digit': ('x//y', x, one),
        'x // y': ('x//y', x, y),
        'x // half size': ('x//y', x, half),
        'x % 1 digit': ('x%y', x, one),
        'x / y': ('x/y', x, y),
        'x << 7': ('x<<y', x, 7),
        'x >> 7': ('x>>y', x, 7),
        'x & y': ('x&y', x, y),
        'x | y': ('x|y', x, y),
        'x ^ y': ('x^y', x, y),
        '-x & y': ('x&y', -x, y),
        '-x': ('-x', x, y),
        '~x': ('~x', x, y),
        'x < y': ('x<y', x, y),
        'x == y': ('x==y', x, x + 1 - 1 if n else x),
        'hash(x)': ('y(x)', x, hash),
    }
    if n:
        ones = big - 1
        # every digit is full, so one carry runs through the whole number
        c['x + y, long carry'] = ('x+y', ones, (big >> 30) + 1)
        c['x - y, long borrow'] = ('x-y', big + (big >> 1), (big >> 1) + 1)
        k = 30 * n // 8 + 1
        if n > 1:
            c['x // y, y 1 digit less'] = ('x//y', x, number(n - 1, 3))
        c['to_bytes'] = ('x.to_bytes(y)', x, k)
        c['to_bytes signed, x < 0'] = ('x.to_bytes(y, signed=True)', -x, k)
        c['from_bytes'] = ('y.from_bytes(x)', x.to_bytes(k), int)
        c['from_bytes signed, x < 0'] = ('y.from_bytes(x, signed=True)', (-x).to_bytes(k, signed=True), int)
    if 0 < n <= 1000:
        c['str(x)'] = ('y(x)', x, str)
        c['int(str)'] = ('y(x)', str(x), int)
    if n in (4, 10, 16, 24, 40, 70, 100, 150):
        c['pow(x, 65537, m)'] = ('pow(x, 65537, y)', y, x)
    if n > 3000:
        for k in 'x * y', 'x * x', 'x * half size', 'x // half size':
            del c[k]
    return c


def mixed_cases():
    """Operands of different sizes at the same place in the code."""
    def pairs(sizes, seed):
        r = random.Random(seed)
        return [(number(r.choice(sizes), r.randrange(3)), number(r.choice(sizes), r.randrange(3)))
                for _ in range(256)]
    for name, sizes in (('1 digit', [1]), ('1-2 digits', [1, 2]), ('1-4 digits', [1, 2, 3, 4]),
                        ('1-20 digits', list(range(1, 21))), ('30-70 digits', list(range(30, 71)))):
        for op in '+', '-', '*', '&', '>>':
            p = pairs(sizes, name)
            if op == '>>':
                p = [(a, 9) for a, _ in p]
            yield f'mixed {op}|{name}', f'for a, b in x: a {op} b', {'x': p}, 256


def interpreter_cases():
    n = 1000
    small, medium, large = list(range(n)), [i * 7919 + 2000 for i in range(n)], [(i + 1) << 40 for i in range(n)]
    for label, l in ('small', small), ('1 digit', medium), ('2 digits', large):
        d = dict.fromkeys(l, 1)
        yield f'd[i]|{label}', 'for i in l: d[i]', dict(l=l, d=d), n
        yield f'd[i] = i|{label}', 'for i in l: d[i] = i', dict(l=l, d=d), n
        yield f'i in d|{label}', 'for i in l: i in d', dict(l=l, d=d), n
        yield f'i + 1.5|{label}', 'for i in l: i + 1.5', dict(l=l), n
        yield f'sum(list)|{label}', 'sum(l)', dict(l=l), n
    yield 'for i in range()|0-1000', 'for i in r: pass', dict(r=range(1000)), n
    yield 'for i in range()|1 digit', 'for i in r: pass', dict(r=range(10**6, 10**6 + 1000)), n
    yield 'for i in range()|2 digits', 'for i in r: pass', dict(r=range(1 << 40, (1 << 40) + 1000)), n
    yield 'bytes[i]|0-1000', 'for i in r: b[i]', dict(r=small, b=bytes(range(250)) * 4), n
    yield 'list[i]|0-1000', 'for i in r: b[i]', dict(r=small, b=small), n


# Small programs

def fib_rec(n):
    return n if n < 2 else fib_rec(n - 1) + fib_rec(n - 2)

def collatz():
    best = 0
    for i in range(1, 700):
        n, k = i, 0
        while n != 1:
            n = 3 * n + 1 if n & 1 else n >> 1
            k += 1
        best = max(best, k)
    return best

def crc32(data=bytes(range(256)) * 4):
    crc = 0xffffffff
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = crc >> 1 ^ 0xedb88320 if crc & 1 else crc >> 1
    return crc ^ 0xffffffff

def xorshift64():
    x = 88172645463325252
    for _ in range(3000):
        x ^= x << 13 & 0xffffffffffffffff
        x ^= x >> 7
        x ^= x << 17 & 0xffffffffffffffff
    return x

def fnv1a64(data=bytes(range(256)) * 12):
    h = 0xcbf29ce484222325
    for b in data:
        h = (h ^ b) * 0x100000001b3 & 0xffffffffffffffff
    return h

def lcg31():
    x = 1
    for _ in range(5000):
        x = (x * 1103515245 + 12345) & 0x7fffffff
    return x

def queens(n=7):
    full = (1 << n) - 1
    def place(cols, l, r):
        if cols == full:
            return 1
        free, total = full & ~(cols | l | r), 0
        while free:
            bit = free & -free
            free ^= bit
            total += place(cols | bit, (l | bit) << 1, (r | bit) >> 1)
        return total
    return place(0, 0, 0)

def pidigits(n=300):
    k, a, b, a1, b1, out = 2, 4, 1, 12, 4, 0
    while out < n:
        p, q, k = k * k, 2 * k + 1, k + 1
        a, b, a1, b1 = a1, b1, p * a + q * a1, p * b + q * b1
        d, d1 = a // b, a1 // b1
        while d == d1 and out < n:
            out += 1
            a, a1 = 10 * (a % b), 10 * (a1 % b1)
            d, d1 = a // b, a1 // b1
    return out

def fib_big(n):
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a

def factorial_loop(n=800):
    r = 1
    for i in range(2, n):
        r *= i
    return r

def product_tree(lo=1, hi=6000):
    if hi - lo < 8:
        r = 1
        for i in range(lo, hi):
            r *= i
        return r
    mid = (lo + hi) // 2
    return product_tree(lo, mid) * product_tree(mid, hi)

def modexp(bits, _cache={}):
    if bits not in _cache:
        r = random.Random(bits)
        _cache[bits] = [r.getrandbits(bits) | 1 << (bits - 1) | 1 for _ in range(3)]
    return pow(*_cache[bits])

PROGRAMS = {
    'recursive fibonacci (small ints)': lambda: fib_rec(18),
    'collatz (1 digit)': collatz,
    'n queens bitmasks (small ints)': queens,
    'LCG, 31 bits (1-3 digits)': lcg31,
    'CRC-32 in Python (2 digits)': crc32,
    'FNV-1a, 64 bits (3-4 digits)': fnv1a64,
    'xorshift, 64 bits (3 digits)': xorshift64,
    'pi, 300 digits (up to 90 digits)': pidigits,
    'pi, 2000 digits (up to 780 digits)': lambda: pidigits(2000),
    'factorial loop 800! (up to 220 digits)': factorial_loop,
    'fibonacci(2000) loop (up to 46 digits)': lambda: fib_big(2000),
    'fibonacci(30000) loop (up to 700 digits)': lambda: fib_big(30000),
    'product tree 6000! (up to 2200 digits)': product_tree,
    'pow() RSA 1024 bits (35 digits)': lambda: modexp(1024),
    'pow() RSA 2048 bits (69 digits)': lambda: modexp(2048),
    'pow() RSA 4096 bits (137 digits)': lambda: modexp(4096),
}


def main():
    if hasattr(sys, 'set_int_max_str_digits'):
        sys.set_int_max_str_digits(0)
    res = {}
    for n in SIZES:
        for name, (expr, x, y) in size_cases(n).items():
            res[f'{name}|{n}'] = time_expr(expr, {'x': x, 'y': y}, 1 if n >= 1000 else UNROLL)
    for gen in mixed_cases, interpreter_cases:
        for name, stmt, ns, k in gen():
            res[name] = time_expr(stmt, ns, 1) / k
    for name, f in PROGRAMS.items():
        res[f'program|{name}'] = time_expr('g()', {'g': f}, 1)
    json.dump(res, sys.stdout)


if __name__ == '__main__':
    main()
