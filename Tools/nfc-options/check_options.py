"""Print a hash of normalization results; it must be the same for every option."""
import hashlib
import random
import sys
from unicodedata import is_normalized, normalize

rng = random.Random(1)
h = hashlib.sha256()
pools = [range(0x20, 0x100), range(0x80, 0x400), range(0x20, 0x3000),
         [0x41, 0x43, 0xC7, 0xE9, 0xA0, 0xBF, 0xC0, 0x2FF, 0x300, 0x301, 0x327, 0x338, 0x345],
         range(0x20, 0x20000)]
strings = [chr(c) for c in range(sys.maxunicode + 1)]
strings += ["a" + chr(c) + "\u0327\u00e9" for c in range(0x3000)]
strings += ["".join(chr(rng.choice(p)) for _ in range(rng.randint(1, 12)))
            for p in pools for _ in range(60000)]
for form in "NFC", "NFD", "NFKC", "NFKD":
    for s in strings:
        n = normalize(form, s)
        assert is_normalized(form, s) == (n == s), (form, s)
        h.update(n.encode("utf-32-le", "surrogatepass") + b"\n")
print(h.hexdigest())
