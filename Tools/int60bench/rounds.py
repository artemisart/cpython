"""Time int operations with several Pythons in turn: python rounds.py OUTDIR ROUNDS name=python.exe ...
Then print, for each operation and size, how much faster each one is than the first."""
import json, os, subprocess, sys
out, rounds = sys.argv[1], int(sys.argv[2])
builds = dict(a.split('=', 1) for a in sys.argv[3:])
here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(out, exist_ok=True)
SCRIPTS = {'bits': ('bench_bits.py', '0.3', '5'), 'digits': ('bench_int.py', '1', '3')}
for r in range(rounds):
    for s, (script, *args) in SCRIPTS.items():
        names = list(builds)
        for name in names[r % len(names):] + names[:r % len(names)]:
            p = subprocess.run([builds[name], os.path.join(here, script), *args], capture_output=True, text=True)
            if p.returncode:
                sys.exit(f'{name} {script}: {p.stderr}')
            with open(f'{out}/{s}-{name}-{r}.json', 'w') as f:
                f.write(p.stdout)
    print('round', r, flush=True)
for s in SCRIPTS:
    best = {}
    for name in builds:
        runs = [json.load(open(f'{out}/{s}-{name}-{r}.json')) for r in range(rounds)]
        best[name] = {k: min(x[k] for x in runs) for k in runs[0]}
    with open(f'{out}/{s}-best.json', 'w') as f:
        json.dump(best, f)
    base, *others = builds
    for name in others:
        sizes = list(dict.fromkeys(k.rsplit('|', 1)[1] for k in best[base]))
        print(f'\n{s}: speed of {name} relative to {base}')
        print(f'{"":22}' + ''.join(f'{x:>6}' for x in sizes))
        for op in dict.fromkeys(k.rsplit('|', 1)[0] for k in best[base]):
            row = [f'{best[base][f"{op}|{x}"] / best[name][f"{op}|{x}"]:6.2f}' if f'{op}|{x}' in best[base] else ' ' * 6 for x in sizes]
            print(f'{op:22}' + ''.join(row))
