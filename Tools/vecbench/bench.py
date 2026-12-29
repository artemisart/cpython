"""Time the operations changed by the six vectorization PR candidates.
Usage: python bench.py [sizes] > out.json    prints {"size|pr|operation": ns per call}
Sizes are characters, bytes, or 30-bit digits for "int +" and "int -".
"""
import json
import operator
import sys
import timeit


def cases(n):
    c = {}
    def add(pr, name, f):
        c[f'{pr}|{name}'] = f
    a = 'a' * n
    text = ('hello, world 42 abcdefg' * (n // 23 + 1))[:n]
    mixed = ('Hello, World 42 abcdefg' * (n // 23 + 1))[:n]
    lat = 'a' * (n - 1) + '\xe9'
    # 1: ASCII str checks
    for m in 'isalpha', 'isalnum', 'isprintable', 'islower':
        add(1, f'str.{m}', getattr(a, m))
    for m in 'isdigit', 'isdecimal':
        add(1, f'str.{m}', getattr('1' * n, m))
    add(1, 'str.isupper', ('A' * n).isupper)
    add(1, 'str.islower text', text.islower)
    add(1, 'str.isalpha fails at 6th', mixed.isalpha)
    add(1, 'str.swapcase', mixed.swapcase)
    add(1, 'str.isalpha latin1', lat.isalpha)
    add(1, 'str.islower latin1', lat.islower)
    add(1, 'str.swapcase latin1', lat.swapcase)
    # 2: bytes checks
    for m in 'isalpha', 'isalnum', 'islower':
        add(2, f'bytes.{m}', getattr(a.encode(), m))
    add(2, 'bytes.isdigit', (b'1' * n).isdigit)
    add(2, 'bytes.isspace', (b' ' * n).isspace)
    add(2, 'bytes.isupper', (b'A' * n).isupper)
    add(2, 'bytes.islower text', text.encode().islower)
    add(2, 'bytes.isalpha fails at 6th', mixed.encode().isalpha)
    add(2, 'bytes.swapcase', mixed.encode().swapcase)
    # 3: repr
    r = lambda s: (lambda: repr(s))
    add(3, 'repr(str)', r(mixed))
    add(3, 'repr(str) with \'', r(("it's " * (n // 5 + 1))[:n]))
    add(3, 'repr(str) \\n per 20', r(('some text in a line\n' * (n // 20 + 1))[:n]))
    add(3, 'repr(str) all \\n', r('\n' * n))
    add(3, 'repr(str) latin1', r(lat))
    add(3, 'repr(bytes)', r(mixed.encode()))
    add(3, 'repr(bytes) \\n per 20', r((b'some text in a line\n' * (n // 20 + 1))[:n]))
    add(3, 'repr(bytes) binary', r((bytes(range(256)) * (n // 256 + 1))[:n]))
    add(3, 'repr(bytearray)', r(bytearray(mixed.encode())))
    # 4: int <-> bytes, n bytes
    raw = (b'\x5a\x91\x13\xc7' * (n // 4 + 1))[:n]
    x = int.from_bytes(raw)
    for order in 'big', 'little':
        add(4, f'int.from_bytes {order}', lambda o=order: int.from_bytes(raw, o))
        add(4, f'int.to_bytes {order}', lambda o=order: x.to_bytes(n, o))
    neg = -(x >> 1) - 1
    nraw = neg.to_bytes(n, signed=True)
    add(4, 'int.from_bytes signed <0', lambda: int.from_bytes(nraw, signed=True))
    add(4, 'int.to_bytes signed <0', lambda: neg.to_bytes(n, signed=True))
    # 5: splitlines
    for name, last in ('ascii', ''), ('latin1', '\xe9'), ('ucs2', '\u20ac'), ('ucs4', '\U0001f600'):
        s = (mixed + last)[-n:]
        add(5, f'splitlines {name} one line', s.splitlines)
        s = (('some text in a line\n' * (n // 20 + 1))[:n] + last)[-n:]
        add(5, f'splitlines {name} 20 per line', s.splitlines)
    add(5, 'splitlines ascii 4 per line', ('abc\n' * (n // 4 + 1))[:n].splitlines)
    add(5, 'splitlines ascii 80 per line', (('x' * 79 + '\n') * (n // 80 + 1))[:n].splitlines)
    add(5, 'bytes.splitlines 20 per line', (b'some text in a line\n' * (n // 20 + 1))[:n].splitlines)
    add(5, 'bytes.splitlines one line', mixed.encode().splitlines)
    # 6: int + and -, n digits
    p = (1 << (30 * n)) // 7
    q = (1 << (30 * n)) // 11
    h = (1 << (30 * max(n // 2, 1))) // 11
    ones = (1 << (30 * n)) - 1
    for op, f in ('+', operator.add), ('-', operator.sub):
        add(6, f'int {op}', lambda f=f: f(p, q))
        add(6, f'int {op} half size', lambda f=f: f(p, h))
    add(6, 'int + 1, full carry', lambda: ones + 1)
    # not touched by any PR: shows the noise between builds
    lst = list(range(n))
    d = dict.fromkeys(lst)
    add(0, 'list copy', lambda: lst[:])
    add(0, 'str.find miss', lambda: mixed.find('#'))
    add(0, 'str.split', text.split)
    add(0, 'sum', lambda: sum(lst))
    add(0, 'dict copy', d.copy)
    add(0, 'int *', lambda: p * 12345)
    return c


if __name__ == '__main__':
    sizes = sys.argv[1] if len(sys.argv) > 1 else '1,8,16,30,64,100,1000'
    res = {}
    for n in map(int, sizes.split(',')):
        for k, f in cases(n).items():
            t = timeit.Timer(f)
            r = 1
            while t.timeit(r) < 3e-4:
                r *= 2
            res[f'{n}|{k}'] = min(t.repeat(7, r)) / r * 1e9
    json.dump(res, sys.stdout)
