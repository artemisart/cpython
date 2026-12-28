"""Compare the options for the NFC quick check (python/cpython PR 164749)."""
import random
from unicodedata import is_normalized, normalize

import pyperf

rng = random.Random(0)
french = "Le café où j'ai déjà déjeuné à Orléans. "   # Latin-1
cyrillic = "Съешь же ещё этих мягких булок да выпей чаю. "


def fill(s, n):
    return (s * (n // len(s) + 1))[:n]


def mix(other, share, n=1000):
    """French text where a random `share` of the characters is `other`."""
    return "".join(other if rng.random() < share else c for c in fill(french, n))


cases = [
    # Latin-1: PR 164749 returns without looking at the characters.
    ("NFC", "Latin-1, 5 chars", "Renée"),
    ("NFC", "Latin-1, 40 chars", french),
    ("NFC", "Latin-1, 1000 chars", fill(french, 1000)),
    # Not Latin-1, but most or all characters are below U+0300.
    ("NFC", "French with oe ligature, 40 chars", "Un œuf et du café, à cœur ouvert, déjà vu"[:40]),
    ("NFC", "French with oe ligature, 1000 chars", fill("Un œuf et du café, à cœur ouvert. ", 1000)),
    ("NFC", "Polish, 1000 chars", fill("Zażółć gęślą jaźń, proszę bardzo. ", 1000)),
    ("NFC", "English with curly quotes, 1000 chars", fill("It’s “fine”, she said, and didn’t look up again. ", 1000)),
    ("NFC", "French, 1 emoji at the end, 1000 chars", fill(french, 999) + "😀"),
    ("NFC", "Latin-1 and Cyrillic, random 10%, 1000 chars", mix("ж", .1)),
    ("NFC", "Latin-1 and Cyrillic, random 50%, 1000 chars", mix("ж", .5)),
    # Nothing or little to skip: the extra test in the loop can only cost.
    ("NFC", "Cyrillic, 5 chars", "Привет"[:5]),
    ("NFC", "Cyrillic, 1000 chars", fill(cyrillic.replace("й", "и").replace("ё", "е"), 1000)),
    ("NFC", "Chinese, 1000 chars", fill("敏捷的棕色狐狸跳过了懒狗", 1000)),
    ("NFC", "Decomposed French, 40 chars", normalize("NFD", french)),
    # Other forms.
    ("NFKC", "Latin-1, 5 chars", "Renée"),
    ("NFKC", "Latin-1, 1000 chars", fill(french, 1000)),
    ("NFKC", "Cyrillic, 1000 chars", fill(cyrillic.replace("й", "и").replace("ё", "е"), 1000)),
    ("NFD", "Decomposed French, 1000 chars", normalize("NFD", fill(french, 1000))),
    # Unchanged code, to show the noise.
    ("NFC", "control: ASCII, 1000 chars", "a" * 1000),
    ("NFD", "control: Latin-1, 40 chars", french),
]

if __name__ == "__main__":
    runner = pyperf.Runner()
    for form, name, s in cases:
        runner.bench_func(f"{form}: {name}", normalize, form, s)
    for name, s in [("Latin-1, 1000 chars", fill(french, 1000)),
                    ("Cyrillic, 1000 chars", cases[11][2])]:
        runner.bench_func(f"is_normalized NFC: {name}", is_normalized, "NFC", s)
