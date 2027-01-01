"""Print a hash of many int operations: run with two Pythons and compare."""
import sys, random, hashlib, math, operator, decimal, marshal, struct
sys.set_int_max_str_digits(0)
seed, n = int(sys.argv[1]), int(sys.argv[2])
R = random.Random(seed)
def rint(maxbits):
    k = R.randrange(6)
    b = R.randrange(1, maxbits)
    if k == 0: x = R.getrandbits(b)
    elif k == 1: x = (1 << b) - 1
    elif k == 2: x = (1 << b) + R.randrange(-2, 3)
    elif k == 3: # runs of ones and zeros
        x = 0
        while x.bit_length() < b:
            r = R.randrange(1, 70)
            x = (x << r) | (((1 << r) - 1) * R.randrange(2)) | (x == 0)
    elif k == 4: x = R.randrange(300)
    else: x = R.getrandbits(b) << R.randrange(130)
    return -x if R.randrange(2) else x
out = {}
def rec(name, f, *args):
    try: r = f(*args)
    except Exception as e: r = type(e).__name__
    if name not in out: out[name] = hashlib.sha256()
    out[name].update(repr(r).encode())
    return r
for i in range(n):
    m = R.choice([64, 130, 200, 400, 2000]) if i % 200 else 30000
    a, b, c = rint(m), rint(m), rint(m)
    s = R.randrange(0, 200)
    for op in ('add sub mul floordiv mod and_ or_ xor truediv lt le eq').split():
        rec(op, getattr(operator, op), a, b)
    rec('sq', operator.mul, a, a)
    rec('divmod', divmod, a, b)
    rec('mulmod', operator.mod, a * b, c)
    rec('lshift', operator.lshift, a, s); rec('rshift', operator.rshift, a, s)
    rec('neg', lambda: (-a, ~a, abs(a), +a, bool(a)))
    rec('hash', hash, a); rec('float', float, a); rec('bits', lambda: (a.bit_length(), a.bit_count()))
    rec('str', str, a); rec('int', int, str(a)); rec('hex', lambda: (hex(a), oct(a), bin(a), format(a, 'x'), f'{a:,}'))
    for base in (2, 8, 16, 32, 3, 7, 36):
        t = ''.join(R.choice('01') for _ in range(R.randrange(1, 90)))
        rec('base%d' % base, int, t, base)
    rec('base36', int, ''.join(R.choice('0123456789abcdefghijklmnopqrstuvwxyz') for _ in range(R.randrange(1, 60))), 36)
    if m <= 400: rec('gcd', math.gcd, a, b); rec('gcd3', math.gcd, a*c, b*c); rec('lcm', math.lcm, a, b)
    elif i % 5 == 0: rec('gcd', math.gcd, a*c, b*c)
    if m <= 200: rec('pow', pow, a, abs(b), c); rec('powinv', pow, a, -1, c); rec('pow2', pow, a, s % 40)
    elif i % 50 == 0: rec('pow', pow, a, abs(b) & ((1<<300)-1), c)
    nb = (a.bit_length() + 8) // 8 + R.randrange(-1, 3)
    for order in 'little', 'big':
        for signed in False, True:
            t = rec('to_bytes', lambda: a.to_bytes(max(nb, 0), order, signed=signed))
            u = R.randbytes(R.randrange(0, 40))
            rec('from_bytes', lambda: int.from_bytes(u, order, signed=signed))
            if isinstance(t, bytes): assert int.from_bytes(t, order, signed=signed) == a
    rec('marshal', marshal.dumps, a, 2); assert marshal.loads(marshal.dumps(a)) == a
    rec('isqrt', math.isqrt, abs(a)); rec('log', lambda: (math.log(abs(a)+1), math.log2(abs(a)+1)))
    rec('decimal', lambda: str(decimal.Decimal(a))); assert int(decimal.Decimal(a)) == a
    rec('fcmp', lambda: (float(a) == a, float(a) < a, float(a) >= a, 1.5 * (a & 0xffffffffffffff), (a & ((1<<59)-1)) + .5, (a & ((1<<59)-1)) / 3))
    rec('round', round, a, -(s % 30)); rec('int(float)', int, R.random() * 2.0**R.randrange(300))
    rec('struct', struct.pack, 'q', a); rec('structQ', struct.pack, 'Q', a)
    rec('sizes', lambda: (range(a, a + 5)[1], [1,2,3][a % 3], 'abc' * (a % 3)))
    L = [rint(m) for _ in range(5)]
    rec('sum', sum, L); rec('sorted', sorted, L); rec('prod', math.prod, L)
for k in sorted(out): print(k, out[k].hexdigest()[:16])
