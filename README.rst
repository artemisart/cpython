CPython speedups
================

This is a fork of `python/cpython <https://github.com/python/cpython>`_ for
making the CPython interpreter and its built-in types faster. The goal is to
get the useful changes accepted upstream, one small pull request at a time.

It is experimental and is not a Python release. To use Python, get it from
`python.org <https://www.python.org/>`_ or build
`upstream CPython <https://github.com/python/cpython>`_.

**Status on 26 December 2026:** nothing has been sent upstream yet. The first
candidate, NFC normalization of Latin-1 strings, is ready to submit.

The default branch, ``fork-readme``, is upstream ``main`` with only this file
changed. The speedups are in the branches below.


Measured improvements
---------------------

"2x faster" means that an operation takes half the time it takes without the
change. All builds use profile-guided optimization (PGO).

NFC normalization of Latin-1 strings
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Branch: `nfc-latin1-fast-path`_

``unicodedata.normalize("NFC", s)`` now returns early for any Latin-1 string,
because NFC never changes one. Measured with GCC 13 on x86-64 Linux:

============  =======  =======  ===========
Length        Before   After    Speedup
============  =======  =======  ===========
5             32 ns    27 ns    1.2x faster
40            74 ns    28 ns    2.7x faster
1,000         959 ns   26 ns    36x faster
============  =======  =======  ===========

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
``comprehensions`` and ``json_loads`` 2% slower. These changes have not been
measured on Linux or Windows.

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

- **Binary codecs:** `unhexlify-speed`_ (hex decoding),
  `base85-decode-speed`_ (Base85 and Ascii85 decoding) and `base64-simd`_.
  Open upstream pull requests already cover base64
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


Building a branch
-----------------

On Linux and macOS, for example::

    git clone --branch nfc-latin1-fast-path https://github.com/artemisart/cpython
    cd cpython
    ./configure --enable-optimizations
    make
    make test

For other platforms and options, see the `upstream README
<https://github.com/python/cpython/blob/main/README.rst>`_ and the
`Developer's Guide <https://devguide.python.org/>`_.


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
.. _unhexlify-speed: https://github.com/artemisart/cpython/tree/unhexlify-speed
.. _base85-decode-speed: https://github.com/artemisart/cpython/tree/base85-decode-speed
.. _base64-simd: https://github.com/artemisart/cpython/tree/base64-simd
.. _vec/ascii-runs: https://github.com/artemisart/cpython/tree/vec/ascii-runs
