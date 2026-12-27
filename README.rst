The goal of this fork is to find stuff we can accelerate and contribute back to cpython.

Measured improvements
---------------------

All builds use PGO.

NFC normalization of Latin-1 strings
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Branch: `nfc-latin1-fast-path`_

``unicodedata.normalize("NFC", s)`` now returns early for any Latin-1 string,
because NFC never changes one. GCC 13 on x86-64 Linux:

============  =======  =======  ===========
Length        Before   After    Speedup
============  =======  =======  ===========
5             32 ns    27 ns    1.2x faster
40            74 ns    28 ns    2.7x faster
1,000         959 ns   26 ns    36x faster
============  =======  =======  ===========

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

**Big ints**, branch `claude/project-thread-67bs20`_. The new addition and
subtraction loops start above 32 digits, and the new multiplication at 10.
Apple M4 Pro, Clang 21:

======================  =======  =========  =========  ==========  ============
Operation               1 digit  10 digits  33 digits  100 digits  1,000 digits
======================  =======  =========  =========  ==========  ============
``x + y``               0.97x    0.94x      1.6x       3.3x        6.4x
``x - y``               1.0x     1.0x       1.6x       3.1x        5.7x
``x * y``               0.95x    1.3x       1.6x       2.0x        2.2x
``x * x``               0.99x    1.4x       1.3x       1.6x        1.6x
``x & y``               0.98x    1.2x       1.5x       2.2x        3.1x
``x.to_bytes()``        0.96x    1.5x       3.5x       5.9x        11x
``int.from_bytes(x)``   1.0x     1.2x       1.8x       3.8x        7.8x
======================  =======  =========  =========  ==========  ============

The gains are smaller on x86-64 Linux with GCC 13 (AMD EPYC), and some
operations get slower:

======================  =======  =========  =========  ==========  ============
Operation               1 digit  10 digits  33 digits  100 digits  1,000 digits
======================  =======  =========  =========  ==========  ============
``x + y``               0.94x    0.96x      1.3x       1.7x        2.4x
``x - y``               1.0x     0.96x      1.6x       2.4x        3.4x
``x * y``               0.98x    0.92x      1.0x       1.2x        1.4x
``x * x``               0.98x    0.80x      0.59x      0.72x       0.80x
``x & y``               1.3x     1.0x       0.93x      0.83x       0.74x
``x.to_bytes()``        1.0x     1.2x       1.7x       2.0x        2.4x
``int.from_bytes(x)``   1.0x     1.2x       1.8x       3.1x        4.8x
======================  =======  =========  =========  ==========  ============

Known slowdowns:

- Squaring runs at 0.57x to 0.94x from 10 digits on x86-64 Linux with GCC and
  Clang, and at 0.67x to 1.0x on ARM Linux. The new code replaces a shortcut
  that upstream has for ``x * x``. This makes ``pow()`` with 1,024 to 4,096-bit
  numbers 5% to 12% slower there. On the M4 and with MSVC it is 5% to 17%
  faster.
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
the Collatz sequence 1.17x. This branch does not compile with MSVC, because of
``void *`` arithmetic in ``Modules/_json.c``. With that line fixed, ``&``,
``|`` and ``^`` on 1-digit ints run at about 0.65x with MSVC, while the other
operators gain about as much as elsewhere.

**Compared with upstream issue** `157742`_. Its three open pull requests
(`157744`_, `157751`_ and `164656`_) mainly speed up other operations. Speedups
at 1,000 digits, unless noted:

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
.. _claude/project-thread-67bs20: https://github.com/artemisart/cpython/tree/claude/project-thread-67bs20
.. _vec/all: https://github.com/artemisart/cpython/tree/vec/all
.. _inline-long-from-long-for-iter-range: https://github.com/artemisart/cpython/tree/inline-long-from-long-for-iter-range
.. _pgo-long-inputs: https://github.com/artemisart/cpython/tree/pgo-long-inputs
.. _claude/project-thread-simbx3: https://github.com/artemisart/cpython/tree/claude/project-thread-simbx3
.. _base85-decode-speed: https://github.com/artemisart/cpython/tree/base85-decode-speed
.. _base64-simd: https://github.com/artemisart/cpython/tree/base64-simd
.. _vec/ascii-runs: https://github.com/artemisart/cpython/tree/vec/ascii-runs
.. _157742: https://github.com/python/cpython/issues/157742
.. _157744: https://github.com/python/cpython/pull/157744
.. _157751: https://github.com/python/cpython/pull/157751
.. _164656: https://github.com/python/cpython/pull/164656
