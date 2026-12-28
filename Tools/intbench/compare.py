"""Compare results of bench_int.py. Usage: python compare.py DIR [label]

DIR holds NAME.ROUND.json files. Speed is base time / NAME time, so above 1 is faster.
base2 is a second identical build of base, so its difference from 1 is noise.
"""
import collections, glob, json, os, sys
from statistics import geometric_mean, median


def load(d):
    runs = collections.defaultdict(list)
    for f in sorted(glob.glob(os.path.join(d, '*.json'))):
        runs[os.path.basename(f).split('.')[0]].append(json.load(open(f)))
    return {name: {k: min(r[k] for r in rs) for k in rs[0]} for name, rs in runs.items()}, runs


def main():
    best, runs = load(sys.argv[1])
    base = best['base']
    names = [n for n in ("pra", "prf", "small0", "small", "mul", "mul0", "vec", "vec2", "interp", "prs", "all", "base2") if n in best]
    print(sys.argv[2] if len(sys.argv) > 2 else sys.argv[1], '- rounds:', len(runs['base']))
    ops = collections.OrderedDict()
    for k in base:
        op, _, size = k.rpartition('|')
        ops.setdefault(op, []).append(size)
    sizes = [s for s in ops['x + y']]
    for n in names:
        print(f'\n== {n}: speed relative to base, by number of 30-bit digits ==')
        print(f'{"":26}' + ''.join(f'{s:>6}' for s in sizes))
        for op, ss in ops.items():
            if set(ss) <= set(sizes):
                print(f'{op:26}' + ''.join(f'{base[f"{op}|{s}"] / best[n][f"{op}|{s}"]:6.2f}' if s in ss else '     .' for s in sizes))
    print('\n== base, ns ==')
    for op, ss in ops.items():
        if set(ss) <= set(sizes):
            print(f'{op:26}' + ''.join(f'{base[f"{op}|{s}"]:6.0f}' if s in ss else '     .' for s in sizes))
    print(f'\n{"other cases":58}{"base":>12}' + ''.join(f'{n:>8}' for n in names))
    for op, ss in ops.items():
        if not set(ss) <= set(sizes):
            for s in ss:
                b = base[f'{op}|{s}']
                print(f'{op + " | " + s:58}{b:>9.1f} ns' + ''.join(f'{b / best[n][f"{op}|{s}"]:8.2f}' for n in names))
    noise = sorted(abs(base[k] / best['base2'][k] - 1) for k in base) if 'base2' in best else [0]
    print(f'\nbase2 against base: median difference {median(noise):.1%}, 95% of cases under {noise[int(len(noise) * .95)]:.1%}')


if __name__ == '__main__':
    main()
