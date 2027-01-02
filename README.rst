The goal of this fork is to find stuff we can accelerate and contribute back to cpython.

Measured improvements
---------------------

All builds use PGO.

NFC normalization
^^^^^^^^^^^^^^^^^

Branch: `nfc-latin1-fast-path`_, upstream pull request `164749`_

The pull request uses the "Both, split" option, chosen from four:

- **Early return:** ``unicodedata.normalize("NFC", s)`` returns at once for any
  Latin-1 string, because NFC never changes one.
- **Skip lookups:** a suggestion from the review, `eendebakpt's branch`_. The
  loop skips the database lookup for characters that cannot matter, such as
  those below U+0300 for NFC.
- **Early, split:** the early return, with a separate loop for each string
  width (1, 2 or 4 bytes per character), as in commit `ac091c0`_.
- **Both, split:** the early return, the skipped lookups and separate loops.

Speedups relative to upstream ``main`` (``9c9af0b``) for 1,000 characters,
unless noted. Values below 1x are slower. Apple M4 Pro with Clang 21:

==============================  ============  ============  ============  ===========
Text                            Early return  Skip lookups  Early, split  Both, split
==============================  ============  ============  ============  ===========
NFC, Latin-1, 5 characters      1.3x          1.1x          1.3x          1.3x
NFC, Latin-1, 40 characters     3.1x          1.2x          3.1x          3.1x
NFC, Latin-1                    53x           1.4x          53x           53x
NFC, Polish                     1.0x          1.4x          1.7x          3.8x
NFC, English with curly quotes  1.0x          1.2x          1.7x          2.8x
NFC, Cyrillic                   1.0x          0.69x         1.7x          1.2x
NFC, Chinese                    1.0x          0.74x         1.9x          1.3x
NFKC, Latin-1                   0.65x         0.64x         1.0x          1.4x
NFKC, Cyrillic                  0.60x         0.41x         1.0x          0.72x
==============================  ============  ============  ============  ===========

x86-64 Linux (Xeon), GCC 13 / Clang 23:

==============================  =============  =============  =============  =============
Text                            Early return   Skip lookups   Early, split   Both, split
==============================  =============  =============  =============  =============
NFC, Latin-1, 5 characters      1.2x / 1.3x    0.99x / 1.2x   1.3x / 1.3x    1.2x / 1.3x
NFC, Latin-1, 40 characters     2.9x / 3.6x    1.2x / 2.4x    3.0x / 3.7x    2.9x / 3.8x
NFC, Latin-1                    39x / 57x      1.8x / 4.6x    39x / 59x      39x / 58x
NFC, Polish                     0.98x / 1.0x   1.9x / 4.3x    1.1x / 1.0x    2.3x / 4.3x
NFC, English with curly quotes  0.99x / 1.0x   0.86x / 1.7x   1.1x / 1.0x    1.0x / 1.3x
NFC, Cyrillic                   1.0x / 0.99x   0.88x / 1.2x   1.1x / 1.0x    1.1x / 1.2x
NFC, Chinese                    1.0x / 1.0x    0.88x / 1.0x   1.1x / 1.0x    1.1x / 1.0x
NFKC, Latin-1                   1.0x / 1.0x    0.80x / 2.0x   1.1x / 1.0x    1.3x / 1.5x
NFKC, Cyrillic                  0.99x / 1.0x   1.1x / 1.2x    1.1x / 1.0x    1.2x / 1.2x
==============================  =============  =============  =============  =============

The builds follow common Python distributions. The M4 build uses Apple Clang
with PGO and LTO, like the macOS installer from python.org. GCC uses PGO and
LTO, like the Docker images. Clang 23 is the toolchain of
`python-build-standalone`_, which uv installs, with its PGO, full LTO and BOLT
flags. One BOLT option, indirect call promotion, is left out because it crashed
``llvm-bolt`` on some builds. Windows is not measured.

Skipping lookups makes some text slower on the M4 and with GCC, but nothing in
the table is slower with Clang 23.

On the M4, the early return alone makes NFKC slower. In ``main``, Clang gives
NFKC a separate loop for each string width, and it stops doing so after any
change to the function. Splitting the loop in the source fixes this. "Early,
split" has no slowdown above the noise in these tables. "Both, split" also
makes ``is_normalized()`` slower on Cyrillic on the M4 (0.68x), but not with
GCC (1.1x) or Clang 23 (1.2x). With GCC, a random mix of half Latin and half
Cyrillic characters runs at 0.90x.

The x86-64 results of "Both, split" are for the final, simplified code (one
check for ASCII and Latin-1). Its M4 results are for the version before that
cleanup.

Noise: two runs of the same build differ by up to 4% on the M4 in nearly all
cases. On x86-64, differences below about 10% are noise. NFD of decomposed
French, not shown, varies by up to 1.8x between two GCC builds of ``main``.

Hex decoding
^^^^^^^^^^^^

Branch: `claude/project-thread-simbx3`_, which replaces ``unhexlify-speed``

``binascii.unhexlify()`` now decodes 32 digits at a time. Speedups are relative
to upstream ``main`` (``4b15f54``). Values below 1x are slower. Apple M4 Pro
with Clang 21, and x86-64 Linux (Xeon) with GCC 13:

===================================  ======  ======
Input                                M4      GCC
===================================  ======  ======
16 digits                            1.04x   1.05x
32 digits                            1.4x    1.3x
64 digits                            1.7x    1.7x
128 digits                           2.5x    2.2x
1,024 digits                         4.9x    3.9x
1,048,576 digits                     7.4x    4.9x
1,024 bytes, newline every 32 bytes  1.8x    1.5x
1,024 bytes, ``:`` after every byte  0.90x   0.84x
===================================  ======  ======

Functions that the branch does not change differ by 4% to 11% between the two
builds, so the 16-digit gains may be noise. Windows is not measured.

Vectorized loops for strings, bytes and integers
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Branch: `claude/project-thread-67bs20`_, which is `vec/all`_ plus fixes for
MSVC and GCC

These changes rewrite loops so that compilers can process many items at once.
Average speedup over 123 operations on x86-64, by input size:

===========  =======  ========  =========  ===========
Compiler     8 items  30 items  100 items  1,000 items
===========  =======  ========  =========  ===========
MSVC 19.52   1.06x    1.15x     1.38x      1.88x
GCC 13       1.09x    1.19x     1.44x      1.73x
Clang 18     1.05x    1.15x     1.53x      2.24x
===========  =======  ========  =========  ===========

Some of the operations at 1,000 items:

==========================  =====  =====  =====
Operation                   MSVC   GCC    Clang
==========================  =====  =====  =====
``str.islower()``, ASCII    49x    58x    30x
``str.isalpha()``, ASCII    17x    26x    17x
``repr(bytes)``             8.8x   8.8x   11x
``int.from_bytes()``        4.8x   3.4x   3.6x
``bytes.upper()``           3.5x   5.1x   5.1x
``str.splitlines()``        2.8x   3.0x   3.7x
int subtraction             2.5x   3.9x   3.8x
int addition                1.8x   2.8x   3.9x
int multiplication          2.0x   1.3x   1.6x
==========================  =====  =====  =====

Some operations are still slower than upstream. At 1,000 items,
``bytearray[::-1]`` runs at 0.6x of the upstream speed with MSVC and 0.8x with
GCC, some UTF-16 and UTF-32 encoding at 0.7x to 0.9x with both, and
``splitlines()`` on strings with characters above U+FFFF at 0.4x with GCC.

Vectorized loops as six pull requests
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Branch: `claude/project-thread-mabujr`_, with all six

Two of them are ready for upstream, each as one commit on ``main`` of
1 January 2027 (``a12aaa0``): `ascii-str-checks`_ (1) and
`int-bytes-conversion`_ (4).

The string, bytes and int parts of the branch above, split into six pull
request candidates. This is their second version, measured on 2026-12-29 with
the compilers and options of common Python distributions:

- **uv:** Clang 23, PGO, full LTO, BOLT and tail calls, on x86-64 Linux.
- **Docker:** GCC 14 with PGO, LTO and the flags of the ``python`` images, on
  x86-64 Linux and ARM Linux.
- **Windows:** MSVC v145 with PGO and tail calls, on x64.
- **M4:** Apple Clang 21 with PGO and LTO, like the python.org installer.

The first rows are for a build of 1 alone. The others are for a build of all
six changes, except 3 to 6 on x86-64 Linux, which were built alone.

1 and 4 were measured again on 2027-01-02, alone: 1 on x86-64 Linux, and 4
on x86-64 Linux, the M4 and Windows (MSVC v145 under Wine on a cloud machine).
4 now also converts negative numbers faster. ARM Linux has the older code of 4.

Sizes are in characters, bytes or 30-bit digits. Ranges cover the operations
of each change, and values below 1x are slower:

==============================================  ======  ==============  ==============  ==============  ==============  ==============
Change                                          Size    uv, x86-64      Docker, x86-64  Docker, ARM     Windows         M4
==============================================  ======  ==============  ==============  ==============  ==============  ==============
1. ASCII ``str`` checks, ``swapcase()``         8       1.2x to 2.0x    1.3x to 3.4x    -               1.4x to 3.7x    1.0x to 2.0x
\                                               30      1.3x to 3.0x    1.6x to 7.6x    -               2.3x to 4.7x    1.0x to 2.3x
\                                               100     1.3x to 4.0x    2.1x to 12x     -               2.5x to 6.4x    1.2x to 3.5x
\                                               1,000   1.3x to 3.9x    2.5x to 16x     -               3.7x to 8.1x    1.2x to 3.4x
1 and 2: ASCII ``str`` checks, ``swapcase()``   8       1.2x to 2.3x    1.2x to 3.8x    1.3x to 3.8x    1.2x to 4.0x    1.1x to 2.1x
\                                               30      1.1x to 4.3x    1.6x to 9.0x    1.6x to 9.3x    2.2x to 5.6x    1.1x to 3.5x
\                                               100     4.2x to 12x     4.5x to 28x     3.5x to 26x     5.6x to 14x     4.2x to 9.8x
\                                               1,000   9.2x to 25x     15x to 103x     10x to 84x      13x to 42x      14x to 27x
2. ``bytes`` checks, ``swapcase()``             8       0.99x to 1.2x   0.96x to 1.3x   0.99x to 1.2x   0.77x to 1.2x   0.95x to 1.2x
\                                               30      0.83x to 1.8x   0.98x to 1.8x   0.98x to 1.5x   0.71x to 1.4x   0.98x to 2.2x
\                                               100     2.3x to 3.8x    2.2x to 5.0x    1.5x to 2.9x    1.9x to 3.0x    3.4x to 5.2x
\                                               1,000   5.0x to 9.0x    3.9x to 18x     2.5x to 8.5x    2.7x to 7.0x    7.4x to 24x
3. ``repr()``, nothing to escape                8       1.1x to 1.3x    1.2x to 1.3x    1.1x to 1.3x    1.1x to 1.3x    1.2x to 1.5x
\                                               30      1.4x to 2.1x    1.5x to 2.2x    1.3x to 1.7x    1.4x to 2.5x    1.5x to 2.1x
\                                               100     2.5x to 4.5x    2.5x to 4.7x    1.9x to 3.3x    2.4x to 4.6x    2.9x to 5.2x
\                                               1,000   5.9x to 10x     6.1x to 12x     4.3x to 8.0x    5.5x to 9.3x    6.1x to 13x
3. ``repr()``, one newline per 20               8       1.2x to 1.3x    1.2x to 1.3x    1.1x to 1.3x    1.1x to 1.3x    1.3x to 1.5x
\                                               30      1.2x            1.2x            1.1x            1.1x to 1.2x    1.1x
\                                               100     1.1x            0.97x to 1.1x   0.98x to 1.0x   0.84x to 1.1x   0.97x to 1.0x
\                                               1,000   1.0x to 1.1x    0.92x to 1.1x   0.95x to 1.0x   0.78x to 1.1x   0.82x to 0.95x
4. ``int.from_bytes()``                         8       1.0x            0.96x to 0.97x  0.99x to 1.0x   0.99x           1.0x
\                                               30      1.2x            1.1x            1.2x            1.2x            1.2x
\                                               100     1.6x            1.3x to 1.5x    1.3x            1.7x            1.6x
\                                               1,000   4.2x to 4.6x    3.1x to 3.8x    2.7x            3.8x to 4.1x    4.7x to 4.8x
4. ``int.to_bytes()``                           8       1.0x            0.95x to 1.0x   0.97x to 0.98x  0.97x           1.0x
\                                               30      1.1x            0.98x to 1.0x   1.0x            0.99x to 1.0x   1.1x to 1.2x
\                                               100     1.9x            1.4x to 1.5x    1.2x            1.5x to 1.6x    2.1x to 2.2x
\                                               1,000   5.4x to 6.0x    3.8x to 3.9x    1.8x            3.0x to 3.5x    8.1x to 8.7x
4. Both, negative numbers                       8       0.96x to 0.99x  0.99x to 1.0x   -               1.0x to 1.1x    1.0x
\                                               30      1.0x to 1.2x    1.0x to 1.1x    -               1.0x to 1.2x    1.1x to 1.2x
\                                               100     1.6x            1.4x            -               1.3x            1.5x to 1.7x
\                                               1,000   3.8x to 3.9x    2.9x to 3.2x    -               1.4x to 1.6x    2.2x to 2.9x
5. ``splitlines()``, one long line              8       1.0x to 1.1x    1.1x to 1.2x    0.95x to 1.1x   1.0x to 1.1x    1.1x to 1.2x
\                                               30      1.1x to 1.3x    1.1x to 1.2x    1.1x to 1.2x    1.1x to 1.3x    1.3x to 1.4x
\                                               100     1.8x to 2.2x    1.6x to 1.7x    1.3x to 1.5x    1.9x to 2.0x    2.0x to 2.2x
\                                               1,000   2.7x to 5.0x    2.8x to 3.2x    1.9x to 3.1x    3.0x to 3.3x    3.8x to 4.8x
5. ``splitlines()``, 20 per line                8       1.0x to 1.1x    1.0x to 1.2x    0.95x to 1.1x   1.0x to 1.1x    1.1x
\                                               30      1.0x to 1.2x    1.0x to 1.1x    1.0x            1.0x to 1.1x    1.1x to 1.2x
\                                               100     1.1x to 1.4x    1.1x to 1.2x    1.1x            1.0x to 1.2x    1.2x to 1.3x
\                                               1,000   1.3x to 1.6x    1.1x to 1.3x    1.1x            1.1x to 1.2x    1.1x to 1.3x
5. ``splitlines()``, emoji                      8       0.98x           1.0x            1.0x            1.0x            0.99x to 1.0x
\                                               30      0.95x to 0.99x  0.92x to 0.93x  0.97x to 0.99x  0.96x to 1.0x   0.98x to 0.99x
\                                               100     0.98x           0.85x to 0.92x  0.98x to 0.99x  1.0x            0.97x to 1.1x
\                                               1,000   0.99x to 1.0x   0.77x to 0.91x  0.99x to 1.0x   0.98x to 1.0x   0.95x to 0.99x
6. Int ``+`` and ``-``                          8       0.97x to 1.0x   0.97x to 0.99x  0.96x to 0.97x  0.99x to 1.0x   0.98x to 1.0x
\                                               30      0.90x to 1.0x   0.96x to 0.99x  0.96x to 0.97x  0.98x to 1.0x   0.95x to 0.97x
\                                               100     1.8x to 2.3x    1.4x to 1.8x    1.2x to 1.3x    1.5x to 1.9x    1.9x to 2.3x
\                                               1,000   4.0x to 5.2x    2.6x to 4.9x    1.6x to 2.5x    2.3x to 4.4x    5.1x to 5.5x
==============================================  ======  ==============  ==============  ==============  ==============  ==============

- **GCC and MSVC only vectorize the loops of 2 if PGO training runs them on
  long inputs.** With the new tests skipped in training, some ``bytes`` checks
  run at 0.14x to 0.36x at 1,000 bytes. The tests are now part of the training.
- 1 on Latin-1 strings: 0.90x to 1.8x with GCC, 0.99x to 1.1x with uv, 0.90x to
  1.1x on Windows and 0.93x to 1.0x on the M4. One exception on the M4 is
  ``isalpha()`` at 0.71x to 0.88x: its loop crosses a 4 KB page boundary in
  that build, and has the same instructions as before.
- 1 also changes ``bytes.islower()`` and ``bytes.isupper()``: 1.1x to 3.0x
  with GCC from 30 bytes, but 0.85x to 0.93x with uv at 30 to 100 bytes. 2
  replaces those loops.
- Slower in 2: checks of 8 to 30 bytes on Windows (0.71x to 0.95x for most of
  them).
- Slower in 3: long ``bytes`` with newlines on Windows (0.78x to 0.84x from 64
  bytes, measured before their test joined the PGO training), and strings of
  only newlines with GCC on x86-64 (0.78x to 0.85x from 30 characters).
- 4 is not slower anywhere beyond the noise. On the M4, the two builds of
  ``main`` differ by 1.2x to 1.3x for ``from_bytes()`` of positive numbers from
  100 bytes. ``str.isprintable()``, which 4 doesn't touch, was 0.67x in its M4
  build. The cause is not known.
- Slower in 5: lines of 4 characters (0.89x to 1.0x). The emoji row with GCC
  on x86-64 is noise between builds: the loop is the same as in ``main``, and
  the build of 3, which doesn't touch it, has the same 0.77x.
- Slower in 6: sums where one carry runs through the whole number (0.77x to
  0.95x from 64 digits). There is no gain up to 30 digits.

Differences below about 10% are noise on most rows. On Windows, two identical
builds of ``main`` differ by more than 5% on a quarter of the rows.

Ideas reused from merged upstream changes
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Branch: `claude/project-thread-7xrpqf`_, one commit per row

Each change applies the idea of a past upstream change to code that it did not
cover. Speedups are relative to upstream ``main`` (``9c9af0b``), on x86-64
Linux (Xeon) with GCC 13, PGO and link-time optimization. Only single
operations were measured, not whole programs:

===========================================  ==================  ==============
Operation                                    Idea from           Speedup
===========================================  ==================  ==============
``hasattr()`` and ``getattr()`` with a       gh-157840           5.2x to 5.5x
default on ``super()``, missing attribute
``bytearray.extend()`` with a list or tuple  ``bytearray()``     1.7x (10
of ints                                      constructor         items), 4.6x to
                                                                 4.8x (1,000)
``tuple()`` of a set, dict or dict keys      gh-158660           1.05x (2
                                                                 items), 1.7x to
                                                                 1.8x (10), 2.7x
                                                                 to 3.0x (100)
``tuple(dict.items())``                      gh-158660           1.1x (10
                                                                 items), 1.3x
                                                                 (100)
``array.array`` of type ``b``, ``B``, ``h``  gh-162507           1.6x (one
or ``H``, storing ints                                           item), 2.6x
                                                                 (from a list)
``timedelta`` times or divided by a number,  gh-162467           1.5x to 2.4x
``%``, and the constructor
``__fspath__``, ``__length_hint__``,         gh-157526           1.2x to 1.3x
``__reversed__`` and ``__complex__``                             (about 15 ns)
written in Python
``reversed()`` of a list or dict             gh-157526           1.1x
===========================================  ==================  ==============

Operations that the branch does not change stay within 6% of upstream. None of
the changed operations is slower: ``tuple(d.values())`` with 2 items and
``timedelta`` results over 292,000 years are unchanged.

Two ideas were dropped. Swapping bytes in one step in ``struct``, like
gh-158567, made no difference with GCC (0.96x to 1.09x). A fast path for
indexing ``range`` was not tried, because upstream declined a similar one in
gh-155385.

Interpreter hot paths
^^^^^^^^^^^^^^^^^^^^^

Branch: `inline-long-from-long-for-iter-range`_

Measured on an Apple M4 Pro with PGO and link-time optimization. The two steps
were each compared with their own baseline, so the numbers cannot be added up.

- **Int arithmetic, shifts, dict access and loop jumps** (``f6866dc56a5``):
  32% less time on an integer loop, 12% less on a CRC-32 program and 1.6% less
  on 20 other programs.
- **Attribute lookups on mixed types,** ``in`` **for lists and tuples, int
  division,** ``array.array`` **stores and thread-local lookups on macOS**
  (``48cec19c0ae`` to ``ccc9ed4882f``): 1.8% faster on average over 42 larger
  benchmarks. The best are ``scimark_fft`` (12%), ``hexiom`` (9%) and
  ``richards`` (7%).

Two identical builds differed by 0.8% in the second comparison, and by 1 to 2
points on the 20 programs in the first, so the small averages are close to the
noise. In the second step, ``spectral_norm`` was 3% slower, and
``comprehensions`` and ``json_loads`` 2% slower. On Linux and Windows, only
int operations and small int programs have been measured (see below).

Int operations by input size
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The int speedups depend mostly on the size of the numbers. Sizes are in digits
of 30 bits, so 33 digits is about 1,000 bits. All builds use PGO and link-time
optimization, and speedups are relative to upstream ``main`` (``f9c9b79``) on
the same machine. Values below 1x are slower.

**Multiplication and squaring**, branch `int-mul-blocks`_. This is the
multiplication part of the big-int branch below, prepared for upstream on its
own. It is measured against upstream ``4b15f54``, or the same change on
``f9c9b79`` for the M4 Pro:

===============  ==================  ========  =========  =========  ==========  ============
Operation        Machine             8 digits  16 digits  33 digits  100 digits  1,000 digits
===============  ==================  ========  =========  =========  ==========  ============
``x * y``        M4 Pro, Clang 21    1.8x      2.8x       2.2x       2.6x        2.5x
\                x86-64, GCC 13      1.4x      1.7x       1.8x       1.8x        1.7x
\                x86-64, Clang 18    1.4x      1.4x       1.3x       1.5x        1.5x
\                x86-64, MSVC        1.2x      1.6x       1.6x       1.8x        1.7x
\                ARM Linux, GCC 13   1.1x      1.3x       1.3x       1.4x        1.4x
``x * x``        M4 Pro, Clang 21    1.2x      1.5x       2.2x       2.9x        2.7x
\                x86-64, GCC 13      1.2x      1.4x       1.4x       1.7x        1.6x
\                x86-64, Clang 18    1.1x      1.2x       1.1x       1.2x        1.2x
\                x86-64, MSVC        1.0x      1.1x       1.4x       2.0x        1.9x
\                ARM Linux, GCC 13   1.1x      1.3x       1.4x       1.6x        1.5x
===============  ==================  ========  =========  =========  ==========  ============

- ``pow()`` with 1,024 to 4,096-bit numbers is 1.13x to 1.20x faster on the
  M4, 1.07x to 1.21x with GCC and MSVC on x86-64, 1.04x to 1.08x on ARM Linux
  and unchanged with Clang on x86-64.
- Slower: with GCC, products where the smaller number has fewer than 8 digits
  run at 0.86x to 1.0x on ARM Linux and 0.92x to 1.0x on x86-64. With MSVC,
  ``to_bytes()`` runs at about 0.9x up to 12 digits, although its code did not
  change.
- The x86-64 results with Clang depend on the processor. An earlier version of
  the change squared 33 digits 1.5x faster on an AMD EPYC 9V45, against 1.1x
  here on an Intel Xeon 8370C.

**Big ints**, branch `claude/project-thread-67bs20`_. The new addition and
subtraction loops start above 32 digits, and the new multiplication at 8.
Apple M4 Pro, Clang 21:

======================  =======  =========  =========  ==========  ============
Operation               1 digit  10 digits  33 digits  100 digits  1,000 digits
======================  =======  =========  =========  ==========  ============
``x + y``               1.0x     0.98x      1.6x       3.2x        6.4x
``x - y``               0.95x    0.99x      1.6x       3.1x        6.0x
``x * y``               1.0x     1.5x       2.1x       2.8x        2.5x
``x * x``               1.0x     1.2x       2.1x       3.2x        2.9x
``x & y``               0.99x    1.1x       1.4x       2.2x        3.1x
``x.to_bytes()``        0.98x    1.5x       3.6x       6.1x        11x
``int.from_bytes(x)``   1.0x     1.2x       1.9x       3.5x        7.1x
======================  =======  =========  =========  ==========  ============

The gains are smaller on x86-64 Linux with GCC 13 (AMD EPYC), and some
operations get slower:

======================  =======  =========  =========  ==========  ============
Operation               1 digit  10 digits  33 digits  100 digits  1,000 digits
======================  =======  =========  =========  ==========  ============
``x + y``               0.97x    0.96x      1.3x       1.8x        2.5x
``x - y``               0.84x    0.97x      1.6x       2.4x        3.6x
``x * y``               1.0x     1.3x       1.8x       1.8x        1.7x
``x * x``               1.0x     1.2x       1.4x       1.6x        1.6x
``x & y``               1.3x     0.99x      0.93x      0.83x       0.74x
``x.to_bytes()``        1.0x     1.2x       1.6x       2.0x        2.4x
``int.from_bytes(x)``   1.0x     1.2x       1.8x       2.9x        4.6x
======================  =======  =========  =========  ==========  ============

Squaring was slower than upstream on Linux (0.57x to 0.94x from 10 digits).
This is fixed, and ``pow()`` with large numbers is now 1.0x to 1.2x as fast as
upstream on every machine.

Known slowdowns:

- ``x + y`` on small cached ints (below 1,025) runs at 0.66x on the M4, which
  is about 1 ns.
- Additions and subtractions where one carry runs through the whole number run
  at 0.72x to 0.92x at 33 digits on every machine.
- ``to_bytes(signed=True)`` of negative numbers runs at 0.67x to 0.86x on the
  M4 from 32 digits.

**Small ints**, branch `inline-long-from-long-for-iter-range`_. Range over the
M4 Pro and x86-64 Linux with GCC and Clang:

==============  ==============  ==============  ==============  ==============
Operation       1 digit         2 digits        4 digits        100 digits
==============  ==============  ==============  ==============  ==============
``x + y``       1.4x to 1.6x    1.2x to 1.3x    1.1x            0.90x to 1.0x
``x - y``       1.0x to 1.3x    1.3x to 1.4x    1.1x to 1.2x    1.0x
``x * y``       1.4x to 1.8x    1.1x to 1.2x    1.1x            1.0x
``x >> 7``      1.5x to 1.7x    1.5x to 1.6x    0.97x to 1.1x   1.0x
``x & y``       1.1x to 1.5x    1.0x to 1.1x    0.98x to 1.1x   0.91x to 1.0x
==============  ==============  ==============  ==============  ==============

On the M4 this makes CRC-32 written in Python 1.31x faster, n queens 1.22x and
the Collatz sequence 1.17x.

With MSVC on Windows, relative to the commit the branch starts from:

==============  ==============  ==============  ==============  ==============
Operation       1 digit         2 digits        4 digits        100 digits
==============  ==============  ==============  ==============  ==============
``x + y``       1.5x            0.94x           1.1x            1.0x
``x - y``       1.3x            1.2x            1.0x            1.0x
``x * y``       1.5x            1.1x            1.0x            1.0x
``x >> 7``      1.4x            1.5x            0.97x           1.0x
``x & y``       1.0x            1.0x            1.0x            1.0x
==============  ==============  ==============  ==============  ==============

- CRC-32 written in Python is 1.21x faster, recursive Fibonacci 1.13x and the
  Collatz sequence 1.11x.
- Slower: ``x | y`` at 0.70x to 0.84x from 2 to 40 digits, ``x * x`` at 0.84x
  to 0.88x from 50 digits, ``sum()`` of small ints and ``to_bytes()`` of
  negative numbers at about 0.88x, and ``pow()`` with 1,024 to 4,096-bit
  numbers at about 0.95x. The branch does not change this code, so the cause
  may be the different PGO profile, but this is not confirmed.
- The branch first failed to compile with MSVC, and ``&``, ``|`` and ``^`` on
  1-digit ints ran at about 0.65x. Its last two commits fix both: with MSVC
  these operators skip the inline code, so they gain nothing there.

**Small results created inline**, branch `int-inline-results`_. This is one part
of the small-int branch. It is not proposed upstream, because most of its gain
is with GCC only; the smaller version below is. It is measured against upstream
``9c9af0b``. Cached ints are those up to 1,024:

==========================  =========  ==========  =========  ===========
Operation                   x86-64,    x86-64,     x86-64,    ARM Linux,
\                           GCC 13     Clang 18    MSVC       GCC 13
==========================  =========  ==========  =========  ===========
``x + y``, cached ints      1.21x      1.02x       1.11x      1.27x
``x - y``, cached ints      1.24x      1.07x       1.06x      1.26x
``x * y``, cached ints      1.11x      1.01x       1.12x      1.17x
``x + y``, 30 bits          1.07x      0.96x       1.12x      1.17x
``range()`` loop, cached    1.04x      1.04x       1.04x      1.28x
``range()`` loop, 30 bits   1.19x      1.01x       1.00x      1.36x
Recursive Fibonacci         1.07x      1.02x       1.03x      1.08x
Collatz sequence            1.07x      1.01x       1.07x      1.05x
==========================  =========  ==========  =========  ===========

- On a second x86-64 machine, 12 small benchmarks are 1.11x faster on average
  with GCC, and 1.01x slower with Clang. So the change brings nothing with
  Clang on x86-64.
- Slower: with GCC on x86-64, ``sum()`` of small ints runs at 0.75x to 0.90x on
  both machines. The change does not touch that code, and the cause is unknown.
- Also slower, but maybe only noise between PGO builds: ``from_bytes()`` from
  100 digits at 0.75x and ``x < y`` and ``x ^ y`` on 1-digit ints at about
  0.92x with GCC, and ``x == y`` from 100 digits at 0.62x to 0.70x with MSVC.
- On the M4 Pro (Clang 21), an empty ``range()`` loop is 1.12x to 1.16x faster
  and a loop that sums ints 1.07x. ``+``, ``-`` and ``*`` barely change, except
  that ``x * y`` on cached ints runs at 0.95x. Two identical builds differ by up
  to 7%.

**Faster range() loops**, branch `range-iter-inline`_. This keeps only the
``range()`` part of the change above, and is prepared for upstream. It is
measured on x86-64 Linux against two builds of upstream ``9c9af0b``:

==============================  =================  ==================
Benchmark                       GCC 13, PGO, LTO   Clang 23, PGO,
                                                   LTO, BOLT (as uv)
==============================  =================  ==================
``range()`` loop, 10 values     1.16x to 1.22x     0.89x to 1.23x
``range()`` loop, cached ints   1.01x to 1.06x     0.87x to 1.01x
``range()`` loop, 30-bit ints   1.14x to 1.22x     0.96x to 1.00x
``[i for i in range(10_000)]``  1.17x to 1.18x     0.84x to 1.23x
Prime sieve                     1.10x to 1.14x     0.92x to 1.05x
Nested loops                    1.06x to 1.07x     0.94x to 1.10x
==============================  =================  ==================

- With GCC, nothing got slower, and ``sum()`` keeps its speed.
- With Clang 23 there is no clear change. Two identical builds differ by up to
  1.7x there, and the patched build is mostly between them.
- On the M4 Pro (Clang 21), a loop over 30-bit ints is 1.10x to 1.15x faster and
  ``[i for i in range(10_000)]`` 1.12x to 1.14x. The prime sieve gains 1.03x,
  and loops over cached ints do not change.
- Slower: on the M4, a loop over values above 30 bits runs at 0.90x to 0.98x.
  Two identical builds differ by 9% there.

**Compared with upstream issue** `157742`_. Its three open pull requests
(`157744`_, `157751`_ and `164656`_) mainly speed up other operations. Speedups
at 1,000 digits, unless noted, measured before the squaring fix:

=================================  ===========  =============  ================
Operation                          Issue        Big-int        Both combined
                                   157742       branch
=================================  ===========  =============  ================
Pi, 2,000 digits, M4               2.3x         1.1x           2.8x
Pi, 2,000 digits, GCC              2.4x         1.0x           2.8x
Fibonacci(30,000), M4              1.0x         4.6x           4.4x
Fibonacci(30,000), GCC             1.0x         2.0x           2.0x
``x >> 7``, M4                     6.0x         1.0x           5.8x
``x // y``, y 1 digit less, M4     1.5x         0.98x          1.4x
``x + y``, M4                      1.0x         6.4x           6.4x
``x * y``, M4                      0.93x        2.2x           2.2x
=================================  ===========  =============  ================

Noise: over about 800 cases, two identical builds differ by less than 10% in
95% of the cases on the M4, 12% with GCC on x86-64, 7% with MSVC, and 4% with
Clang on x86-64 and on ARM Linux. On the M4, ``from_bytes()`` and ``x | y``
differ by about 20% between identical builds for 1,000 digits.

60-bit int digits (prototype)
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Branch: `claude/project-thread-dt1vr2`_ (``65db411``), built with
``./configure --enable-big-digits=60``, or ``build.bat --enable-big-digits=60``
on Windows

CPython stores ints in digits of 30 bits. This prototype stores them in digits
of 60 bits. The default stays 30. Ints of 31 to 60 bits then fit in one digit
and take the same fast paths as small ints, and large ints have half as many
digits. An int takes as much memory as before.

It is measured on a Xeon (x86-64, 2.1 GHz) against two builds of upstream
``main`` (``35585a0``), with two compilers:

- Linux: built like uv's Python, with Clang 23, PGO, full LTO and BOLT.
- MSVC: built on Windows like the python.org and uv installers, with Visual
  Studio 2026, PGO and tail calls. The JIT is built but off. These builds were
  timed under Wine on the same Linux machine, and only for int operations.

**pyperformance** (1.14.0) on Linux, measured on the earlier version
``d4f2777``, is 1.02x to 1.03x faster on average over 122
results, and the two builds of ``main`` have the same average:

================================  =======
Benchmark                         Speedup
================================  =======
``pidigits``                      1.8x
``crypto_pyaes``                  1.6x
``async_tree``, CPU and I/O mix   1.2x to 1.3x
The other 116, on average         1.01x
================================  =======

The ``async_tree`` mix gains because it computes ``math.factorial(500)``. The
only clear slowdown is ``go`` (0.95x). ``fastapi_http`` is at 0.94x, but the
two builds of ``main`` differ by 9% there. Most other changes are within the
noise: the two builds of ``main`` differ by more than 2% in half of the
results, and by more than 6% in one of ten. ``genshi`` does not run on this
version of Python.

**Int operations**, speedups by size in bits. Values below 1x are slower.

Linux, Clang:

========================  =======  =======  =======  ========  ========  ==========  ===========
Operation                 20 bits  40 bits  64 bits  128 bits  300 bits  3,000 bits  30,000 bits
========================  =======  =======  =======  ========  ========  ==========  ===========
``x + y``                 0.96x    2.2x     0.90x    1.1x      1.1x      1.9x        2.0x
``x - y``                 1.0x     2.5x     1.1x     1.2x      1.2x      2.0x        2.0x
``x * y``                 2.2x     1.4x     1.1x     1.2x      2.2x      2.7x        2.8x
``x // y`` [1]_           1.0x     2.1x     1.9x     1.1x      1.5x      3.3x        2.7x
``x % 1000``              1.0x     1.3x     1.1x     1.4x      1.5x      2.2x        2.4x
``x / y``                 1.0x     1.1x     1.2x     1.3x      1.5x      2.3x        2.4x
``x & y``                 1.0x     1.6x     1.0x     1.1x      1.1x      1.1x        0.98x
``x ^ y``                 1.0x     1.7x     0.99x    1.0x      1.1x      0.89x       0.70x
``x >> 3``                1.0x     1.4x     1.0x     1.1x      1.1x      1.2x        1.1x
``x << 3``                1.0x     1.5x     1.0x     1.1x      1.0x      1.6x        1.6x
``x < y``                 1.0x     1.7x     1.3x     1.3x      1.3x      1.3x        1.1x
``hash(x)``               1.0x     1.4x     1.3x     1.4x      1.7x      2.1x        2.0x
``x.to_bytes()``          0.99x    1.0x     1.0x     1.0x      1.0x      1.3x        1.3x
``int.from_bytes(x)``     1.0x     1.1x     0.97x    0.98x     0.98x     1.0x        1.0x
``str(x)``                1.0x     1.0x     0.99x    1.1x      1.2x      2.0x        4.8x
``int(string)``           0.99x    1.1x     1.0x     0.98x     1.1x      1.6x        2.1x
``x * 1.5``               1.0x     2.6x     1.0x     1.0x
========================  =======  =======  =======  ========  ========  ==========  ===========

Windows build, MSVC:

========================  =======  =======  =======  ========  ========  ==========  ===========
Operation                 20 bits  40 bits  64 bits  128 bits  300 bits  3,000 bits  30,000 bits
========================  =======  =======  =======  ========  ========  ==========  ===========
``x + y``                 1.0x     2.3x     1.0x     1.1x      1.1x      1.4x        1.7x
``x - y``                 1.1x     2.4x     1.0x     1.0x      1.1x      1.8x        1.8x
``x * y``                 2.6x     1.3x     1.1x     1.3x      2.1x      3.3x        3.0x
``x // y`` [1]_           0.99x    2.2x     1.9x     1.1x      1.5x      2.5x        2.4x
``x % 1000``              0.97x    1.3x     1.0x     1.3x      1.2x      1.9x        2.2x
``x / y``                 0.96x    1.1x     1.1x     1.2x      1.3x      1.7x        1.9x
``x & y``                 1.0x     1.5x     1.0x     1.1x      1.1x      1.3x        1.5x
``x ^ y``                 1.0x     1.7x     1.0x     1.1x      1.1x      1.4x        1.6x
``x >> 3``                1.0x     1.4x     0.96x    1.0x      1.1x      1.1x        1.0x
``x << 3``                0.97x    1.5x     1.0x     1.0x      1.1x      1.3x        1.5x
``x < y``                 1.0x     1.5x     1.1x     1.1x      1.0x      1.1x        1.0x
``hash(x)``               1.0x     1.4x     1.3x     1.3x      1.4x      2.0x        1.9x
``x.to_bytes()``          1.2x     1.0x     1.0x     1.0x      1.3x      1.2x        1.2x
``int.from_bytes(x)``     0.99x    1.1x     0.98x    0.97x     0.94x     0.94x       1.0x
``str(x)``                1.0x     1.1x     1.0x     1.1x      1.3x      3.2x        6.6x
``int(string)``           0.98x    0.97x    0.98x    0.99x     1.2x      1.9x        2.5x
``x * 1.5``               1.0x     3.5x     1.0x     1.0x
========================  =======  =======  =======  ========  ========  ==========  ===========

.. [1] y has half as many bits as x.

**Programs** written in Python:

========================================  =========  =======
Program                                   uv, Linux  MSVC
========================================  =========  =======
Recursive Fibonacci (small ints)          1.0x       1.0x
Collatz sequence, n queens (small ints)   1.0x       1.0x
CRC-32 (32 bits)                          1.3x       1.4x
Random numbers, LCG (31 to 61 bits)       1.3x       1.3x
FNV-1a hash (64 to 104 bits)              1.0x       1.1x
xorshift (64 bits)                        1.0x       1.0x
Pi, 300 decimal digits                    1.5x       1.3x
Pi, 2,000 decimal digits                  1.7x       1.5x
Fibonacci(30,000), loop                   1.8x       1.6x
``pow()``, RSA 1,024 bits                 2.4x       2.3x
``pow()``, RSA 4,096 bits                 3.3x       2.8x
========================================  =========  =======

- Ints up to 30 bits keep their speed. Their products gain when the result has
  31 to 60 bits, because it now fits in one digit.
- Slower on Linux: ``x ^ y`` from about 700 bits (0.67x to 0.93x) and ``x & y``
  from 90,000 bits (0.76x to 0.92x). For ``^``, Clang no longer vectorizes the
  loop in the PGO build. In a plain ``-O3`` build both keep their speed. MSVC
  does not have these slowdowns.
- Also slower on Linux: ``x + y`` at 64 bits (0.90x) and ``x << 7`` at 90 bits
  (0.91x).
- Slower with MSVC: ``-x`` up to 30 bits (0.72x to 0.75x, 2 ns) and at 62 to 90
  bits (0.86x to 0.89x), ``x.bit_count()`` (0.9x), ``hash(x)`` of cached ints
  (0.87x to 0.92x), dict lookups with keys of 31 to 60 bits (0.86x to 0.90x) and
  ``int.from_bytes()`` of 120 to 720 bits (0.90x to 0.98x). In a second MSVC
  build of the same code (without the JIT), ``-x`` runs at 0.84x to 0.87x and ``hash(x)`` keeps
  its speed, so a part of this is the code layout.
- Large products also beat `int-mul-blocks`_: in plain ``-O3`` builds,
  ``x * y`` at 3,000 bits is 3.4x faster than ``main`` with 60-bit digits, and
  2.1x with the blocks.
- ``str()`` at 30,000 bits also gains because it switches to the ``_pylong``
  module at 14,400 bits instead of 30,000. This does not need 60-bit digits: in
  a plain ``-O3`` build, switching at 12,000 bits makes ``main`` 1.5x to 1.8x
  faster from 15,000 to 30,000 bits.
- A compatible alternative, tried only as a quick test: keep 30-bit digits in
  memory and compute on two digits at a time. Wheels for 30-bit digits then work
  unchanged. In plain ``-O3`` Linux builds, ``x * y`` from 600 bits is 2.3x to
  3.3x faster than ``main`` (3.2x to 3.9x with 60-bit digits), and ``x + y``
  from 2,000 bits 1.4x to 1.6x (1.5x to 1.9x). Below 100 bits this version is
  slower (0.8x to 0.9x), because it has no fast path for these sizes yet.
- Tests: the full test suite has no failure that ``main`` does not have, on
  Linux (debug build) and on Windows (PGO build).
- Limits: it needs a 64-bit platform. ARM and macOS are not measured.
- C extensions: wheels compiled for 30-bit digits install and load, but those
  that read the digits give wrong results without an error. ``msgspec`` and
  ``msgpack`` then write 2\ :sup:`32` as 0, and ``numpy.random`` returns numbers
  outside the requested range. They work once recompiled (numpy 2.6.0 passes its
  tests like with ``main``), and ``gmpy2`` works either way. Three projects also need a code change: ``orjson``
  (fixed 32-bit digits), Cython (``x * 1000`` overflows from 2\ :sup:`53`, and
  int and float comparisons are wrong above it) and ``jpype1`` (its source
  refuses this digit size). A different ABI tag would stop pip from installing
  the 30-bit wheels.
- Noise: the two builds of ``main`` differ by less than 2% in two thirds of the
  int results on Linux, and by less than 6% in 95% of them. With MSVC it is 4%
  and 19%. Most of the large differences are at 700 to 1,000 bits
  and at 9,000 bits.

Ints up to 64 bits, with 30-bit digits
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Branch: `claude/project-thread-rtf931`_ (``842146e``)

CPython has fast paths for ints of one digit (30 bits). This branch makes them
faster, adds them for ints of up to 64 bits, and keeps the format of ints:

- The operators, ``pow()``, comparisons and conversions compute with one or two
  machine words instead of a loop over the digits.
- The interpreter's specialized instructions for ``+ - *`` and comparisons
  accept these ints, and a new one handles the other operators.
- Results are written into an int that is no longer used, if there is one: a
  temporary result, or the old value of the variable in ``x = x + 1``.
  Otherwise the fast paths take a freed int without any function call.
- Freed ints of up to 64 bits are kept for reuse, with upstream pull request
  `162173`_ by Cody Maloney, included unchanged.
- ``str()``, ``int("...")``, ``hex()``, ``bin()``, ``math.gcd()``, ``sum()``,
  ``min()`` and ``max()`` use faster algorithms, and dicts, sets, sorting and
  ``in`` compare ints directly.

It is measured on x86-64 Linux (Xeon, 2.1 GHz) against two builds of upstream
``main`` (``e8b5ab6``), all built like uv's Python: Clang 23, PGO, full LTO and
BOLT. The JIT is built but off.

**Int operations**, by size of x. The "cached" ints are 700 and 13. Values
below 1x are slower:

====================  ======  =======  =======  =======
Operation             cached  30 bits  60 bits  64 bits
====================  ======  =======  =======  =======
``x + y``             1.1x    1.2x     1.6x     1.3x
``z = x + y``         1.1x    1.2x     1.7x     1.4x
``i += 1``            \       1.2x     1.6x     1.4x
``x - y``             1.0x    1.1x     1.6x     1.4x
``x * y``             1.0x    2.2x     1.8x     2.0x
``x // y``            1.3x    1.3x     1.3x     1.2x
``x % y``             1.6x    1.5x     3.3x     3.0x
``x / y``             1.2x    1.3x     3.7x     4.2x
``divmod(x, y)``      0.99x   1.1x     2.1x     1.9x
``x & y``             1.2x    1.3x     1.5x     1.3x
``x | y``             1.2x    1.4x     1.5x     1.5x
``x ^ y``             1.3x    1.4x     1.7x     1.5x
``x << 7``            1.6x    2.1x     1.6x     1.6x
``x >> 7``            1.6x    1.5x     1.6x     1.6x
``-x``                1.1x    1.0x     1.8x     1.4x
``x < y``             1.1x    1.1x     1.2x     1.3x
``x == y``            1.1x    1.1x     1.3x     1.3x
``x**2``              1.7x    2.2x     2.5x     2.5x
``pow(x, 65537, y)``  2.1x    3.1x     9.9x     11x
``d[x]``              0.94x   1.3x     1.4x     1.4x
``x in list``         2.2x    1.7x     1.4x     1.4x
``sorted(list)``      1.1x    0.99x    1.3x     1.4x
``sum(list)``         2.8x    3.2x     9.5x     7.8x
``max(list)``         7.1x    7.4x     2.0x     1.7x
``hash(x)``           1.1x    1.1x     1.4x     1.4x
``float(x)``          1.0x    1.0x     2.3x     2.2x
``str(x)``            1.1x    1.2x     1.6x     1.8x
``int("...")``        1.9x    1.9x     2.0x     1.8x
``hex(x)``            1.1x    1.2x     1.4x     1.4x
``bin(x)``            1.3x    1.6x     1.8x     1.8x
``gcd(x, y)``         1.2x    1.3x     1.4x     2.4x
``x + 1.5``           0.94x   0.95x    2.2x     2.3x
``x.to_bytes()``      1.1x    1.1x     1.3x     1.2x
``array("Q", list)``  1.0x    1.0x     2.4x     2.3x
``list(array("Q"))``  1.3x    1.0x     0.98x    0.96x
====================  ======  =======  =======  =======

The average over about 100 operations is 1.17x for cached ints, 1.25x at 30
bits, 1.52x at 60 bits, 1.47x at 64 bits, and 1.13x at 150 bits, which has no
fast path for most operators but gains from the other changes.

**Small programs** written in Python (1.45x on average):

==========================  =======
Program                     Speedup
==========================  =======
Euclid's algorithm          2.07x
Modular power, 61 bits      1.99x
Random numbers, 31-bit LCG  1.74x
FNV-1a hash                 1.73x
Bitboards                   1.73x
SplitMix64 random numbers   1.64x
xorshift64 random numbers   1.63x
CRC-32                      1.61x
Timestamps in nanoseconds   1.46x
Dictionary with int keys    1.38x
Fibonacci up to 90          1.30x
Collatz sequence            1.26x
Sum of the digits           1.15x
Recursive Fibonacci         1.03x
Prime sieve                 1.03x
Float loop                  1.02x
==========================  =======

**pyperformance** (1.14.0) is 1.01x faster on average over 122 benchmarks.
``crypto_pyaes`` is 1.3x to 1.6x faster, ``deepcopy_memo`` 1.1x to 1.2x and
``spectral_norm`` 1.1x. Most of the others change by less than the noise, which
was high: both builds ran side by side, and benchmarks that changed by more
than 7% were repeated.

- Slower in pyperformance: ``unpack_sequence`` (0.94x). The branch does not
  change unpacking, so this is probably the code layout.
- Slower: ``x + 1.5`` with ints of up to 30 bits (0.94x), ``d[x]`` with cached
  ints (0.94x), ``-x // y`` from 60 bits (0.91x to 0.96x) and
  ``dict.fromkeys(list)`` from 60 bits (0.91x to 0.97x). The last one executes
  4% fewer instructions than on ``main``, so this is probably the code layout.
- Also slower above 64 bits: ``hex(x)``, ``x.to_bytes(20)`` and ``f"{x:,}"``
  (0.93x at 150 bits).
- ``sum()`` of ints and floats can give a different last digit when the ints
  add up to more than 63 bits. It then uses the more accurate float summation
  that it already used below 63 bits.
- Without a 128-bit C type (MSVC, 32-bit systems), only ints of up to 60 bits
  have fast paths. These systems, ARM and macOS are not measured.
- Compared with the 60-bit digits above, this gains more at 61 to 64 bits and
  for ``x / y``, but less for ``+``, ``-`` and ``&`` at 31 to 60 bits, and
  nothing for large ints.
- Open pull requests `159688`_ and `162173`_ overlap with a part of this.
- Noise: the two builds of ``main`` differ by more than 5% in 69 of the 526
  int results. ``sorted(list)`` at 30 bits is one of them.

**Faster sum() of ints**, branch `sum-int-lists`_. This is a small part of the
change above, prepared for upstream on its own (issue `68264`_). ``sum()`` adds
the ints of a list or a tuple without calling the iterator for each item. It
keeps the total in 64 bits, so large totals gain nothing here. It is measured on
x86-64 Linux against upstream ``a12aaa0``, for 1,000 items:

=============================  ================  ===============
Benchmark                      GCC 13, PGO, LTO  Clang 23, PGO,
                                                 LTO, BOLT (as
                                                 uv)
=============================  ================  ===============
``sum(list)``, small ints      3.9x              2.4x
``sum(list)``, 30-bit ints     3.4x              2.7x
``sum(list)``, 40-bit ints     1.9x              1.6x
``sum(list)``, 60-bit ints     0.99x             0.97x
``sum(list)``, bools           3.8x              2.8x
``sum(list)``, floats          1.0x              1.0x
``sum(tuple)``, small ints     3.5x              2.2x
``sum([1, 2, 3])``             1.3x              1.1x
``sum(generator)``             1.1x              1.0x
=============================  ================  ===============

Nothing is clearly slower. ARM, macOS and Windows are not measured.

Longer inputs for PGO training
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Branch: `pgo-long-inputs`_

PGO trains on short inputs, so compilers leave many loops unoptimized for long
ones. Adding long inputs to the training makes GCC 13 builds 1.11x to 1.16x
faster on average at 1,000 items. It barely helps Clang.


Not measured yet
----------------

These branches have no recorded benchmark results, so they are ideas rather
than achieved improvements.

- **Binary codecs:** `base85-decode-speed`_ (Base85 and Ascii85 decoding) and
  `base64-simd`_. Open upstream pull requests already cover base64
  (`162829 <https://github.com/python/cpython/pull/162829>`_ and
  `162443 <https://github.com/python/cpython/pull/162443>`_).
- **Faster imports:** the ``perf/*`` branches load fewer modules in
  ``email``, ``traceback`` and ``dataclasses``, and do less work in
  ``importlib`` and ``inspect``.
- **Experiments:** the ``experiment/*`` branches try changes to ``marshal``,
  import locks, dataclasses, named tuples and code objects.
- **More text loops:** `vec/ascii-runs`_ speeds up UTF-8 encoding,
  normalization and escape decoding for mostly ASCII text.

See `all branches <https://github.com/artemisart/cpython/branches/all>`_.
The other ``vec/*`` branches are mostly the separate parts of ``vec/all``, and
most of the remaining ones are old copies of upstream work.


Copyright and license
---------------------

Copyright © 2001 Python Software Foundation.  All rights reserved.

This fork keeps the CPython license. See `LICENSE <LICENSE>`_ for the full
text, the other copyright holders and the history of the software.


.. _nfc-latin1-fast-path: https://github.com/artemisart/cpython/tree/nfc-latin1-fast-path
.. _164749: https://github.com/python/cpython/pull/164749
.. _eendebakpt's branch: https://github.com/eendebakpt/cpython/tree/unicodedata-quickcheck-skip-lookup
.. _ac091c0: https://github.com/artemisart/cpython/commit/ac091c0
.. _python-build-standalone: https://github.com/astral-sh/python-build-standalone
.. _int-mul-blocks: https://github.com/artemisart/cpython/tree/int-mul-blocks
.. _int-inline-results: https://github.com/artemisart/cpython/tree/int-inline-results
.. _range-iter-inline: https://github.com/artemisart/cpython/tree/range-iter-inline
.. _claude/project-thread-67bs20: https://github.com/artemisart/cpython/tree/claude/project-thread-67bs20
.. _claude/project-thread-dt1vr2: https://github.com/artemisart/cpython/tree/claude/project-thread-dt1vr2
.. _claude/project-thread-rtf931: https://github.com/artemisart/cpython/tree/claude/project-thread-rtf931
.. _sum-int-lists: https://github.com/artemisart/cpython/tree/sum-int-lists
.. _68264: https://github.com/python/cpython/issues/68264
.. _ascii-str-checks: https://github.com/artemisart/cpython/tree/ascii-str-checks
.. _int-bytes-conversion: https://github.com/artemisart/cpython/tree/int-bytes-conversion
.. _claude/project-thread-mabujr: https://github.com/artemisart/cpython/tree/claude/project-thread-mabujr
.. _vec/all: https://github.com/artemisart/cpython/tree/vec/all
.. _inline-long-from-long-for-iter-range: https://github.com/artemisart/cpython/tree/inline-long-from-long-for-iter-range
.. _pgo-long-inputs: https://github.com/artemisart/cpython/tree/pgo-long-inputs
.. _claude/project-thread-simbx3: https://github.com/artemisart/cpython/tree/claude/project-thread-simbx3
.. _claude/project-thread-7xrpqf: https://github.com/artemisart/cpython/tree/claude/project-thread-7xrpqf
.. _base85-decode-speed: https://github.com/artemisart/cpython/tree/base85-decode-speed
.. _base64-simd: https://github.com/artemisart/cpython/tree/base64-simd
.. _vec/ascii-runs: https://github.com/artemisart/cpython/tree/vec/ascii-runs
.. _157742: https://github.com/python/cpython/issues/157742
.. _157744: https://github.com/python/cpython/pull/157744
.. _157751: https://github.com/python/cpython/pull/157751
.. _164656: https://github.com/python/cpython/pull/164656
.. _159688: https://github.com/python/cpython/pull/159688
.. _162173: https://github.com/python/cpython/pull/162173
