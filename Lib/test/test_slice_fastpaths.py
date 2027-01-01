"""Tests for the BINARY_SLICE / STORE_SLICE fast paths.

The specializing interpreter avoids building a slice object for
``container[start:stop]`` (BINARY_SLICE) and ``container[start:stop] = value``
(STORE_SLICE) when the container is an exact bytes, bytearray or list and the
bounds are None or exact compact ints.  These tests check that the results
are identical to the generic path, including for the fallback cases (bools,
int subclasses, objects with __index__, huge ints, subclasses and other
container types).
"""

import array
import dis
import sys
import unittest
import weakref

from test import support


class IntSubclass(int):
    pass


class Index:
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def __index__(self):
        self.calls += 1
        return self.value


class RaisingIndex:
    def __index__(self):
        raise RuntimeError("boom")


class NotAnIndex:
    pass


class BytesSubclass(bytes):
    pass


class ByteArraySubclass(bytearray):
    pass


class ListSubclass(list):
    pass


class RecordingGetItem:
    def __init__(self):
        self.calls = []

    def __getitem__(self, item):
        self.calls.append(item)
        return "recorded"


class RecordingSetItem:
    def __init__(self):
        self.calls = []

    def __setitem__(self, item, value):
        self.calls.append((item, value))


class CustomIterable:
    def __init__(self, items):
        self.items = list(items)

    def __iter__(self):
        return iter(self.items)


class CustomSequence:
    """Only the sequence protocol; PySequence_Fast() walks it by index."""

    def __init__(self, items):
        self.items = list(items)
        self.calls = 0

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        self.calls += 1
        if index >= len(self.items):
            raise IndexError
        return self.items[index]


class RaisingIterable:
    def __iter__(self):
        raise ValueError("boom")


def binary_slice(container, start, stop):
    # Compiles to BINARY_SLICE.
    return container[start:stop]


def store_slice(container, start, stop, value):
    # Compiles to STORE_SLICE.
    container[start:stop] = value


BOUNDS = [
    None, 0, 1, 2, 3, 5, 7, 8, 9, -1, -2, -3, -7, -8, -9,
    10**9, -10**9, 2**30 - 1, -(2**30 - 1), 2**30, -(2**30),
    2**60, -(2**60), 10**20, -10**20,
]
FALLBACK_BOUNDS = [True, False, IntSubclass(2), IntSubclass(-3)]


def generic_binary_slice(container, start, stop):
    # A step argument compiles to BUILD_SLICE + BINARY_SUBSCR, which skips
    # the BINARY_SLICE fast paths.
    return container[start:stop:1]


def generic_store_slice(container, start, stop, value):
    # BUILD_SLICE + STORE_SUBSCR, which skips the STORE_SLICE fast paths.
    container[start:stop:1] = value


class SliceOpcodeTests(unittest.TestCase):

    @support.cpython_only
    def test_test_helpers_use_slice_opcodes(self):
        self.assertIn("BINARY_SLICE",
                      [i.opname for i in dis.get_instructions(binary_slice)])
        self.assertIn("STORE_SLICE",
                      [i.opname for i in dis.get_instructions(store_slice)])
        self.assertIn("BUILD_SLICE",
                      [i.opname for i in dis.get_instructions(generic_binary_slice)])
        self.assertNotIn("BINARY_SLICE",
                         [i.opname for i in dis.get_instructions(generic_binary_slice)])
        self.assertIn("BUILD_SLICE",
                      [i.opname for i in dis.get_instructions(generic_store_slice)])
        self.assertIn("STORE_SUBSCR",
                      [i.opname for i in dis.get_instructions(generic_store_slice)])


class BinarySliceTests(unittest.TestCase):
    CONTAINERS = (
        bytes(b"abcdefgh"),
        bytearray(b"abcdefgh"),
        [0, 1, 2, 3, 4, 5, 6, 7],
        (0, 1, 2, 3, 4, 5, 6, 7),
        "abcdefgh",
        b"",
        bytearray(),
        [],
    )

    def test_bounds_grid_matches_generic_path(self):
        for container in self.CONTAINERS:
            for start in BOUNDS:
                for stop in BOUNDS:
                    with self.subTest(container=container, start=start,
                                      stop=stop):
                        expected = generic_binary_slice(container, start, stop)
                        actual = binary_slice(container, start, stop)
                        self.assertEqual(actual, expected)
                        self.assertIs(type(actual), type(expected))

    def test_fallback_bounds_match_generic_path(self):
        for container in self.CONTAINERS:
            for start in FALLBACK_BOUNDS:
                for stop in FALLBACK_BOUNDS:
                    with self.subTest(container=container, start=start,
                                      stop=stop):
                        expected = generic_binary_slice(container, start, stop)
                        actual = binary_slice(container, start, stop)
                        self.assertEqual(actual, expected)
                        self.assertIs(type(actual), type(expected))

    def test_huge_bounds(self):
        b = bytes(b"abcdefgh")
        self.assertEqual(binary_slice(b, -(10**20), 10**20), b)
        self.assertEqual(binary_slice(b, 10**20, -(10**20)), bytes())
        self.assertEqual(binary_slice(b, -(10**20), -10**20), bytes())
        lst = list(range(8))
        self.assertEqual(binary_slice(lst, -(10**20), 10**20), lst)
        self.assertEqual(binary_slice(lst, 10**20, -(10**20)), [])
        self.assertEqual(binary_slice(lst, 2**62, 2**63), [])

    def test_bytes_identity(self):
        b = bytes(b"abcdefgh")
        # A full slice of exact bytes returns the original object.
        self.assertIs(binary_slice(b, None, None), b)
        self.assertIs(binary_slice(b, 0, 8), b)
        self.assertIs(binary_slice(b, -(10**20), 10**20), b)
        # Partial slices are new objects with the same value.
        part = binary_slice(b, 0, 7)
        self.assertEqual(part, b[:7])
        self.assertIsNot(part, b)
        # Empty slices return the empty bytes singleton.
        self.assertIs(binary_slice(b, 2, 1), bytes())
        self.assertIs(binary_slice(b, 8, 8), bytes())
        self.assertIs(binary_slice(b, 10**20, 10**20), bytes())

    def test_bytearray_slice_is_a_copy(self):
        ba = bytearray(b"abcdefgh")
        full = binary_slice(ba, None, None)
        self.assertIsNot(full, ba)
        self.assertEqual(full, ba)
        self.assertIs(type(full), bytearray)
        full[0] = ord("z")
        self.assertEqual(binary_slice(ba, None, None), bytearray(b"abcdefgh"))
        part = binary_slice(ba, 1, 3)
        self.assertEqual(part, bytearray(b"bc"))
        self.assertIsNot(part, ba)
        part[0] = ord("z")
        self.assertEqual(binary_slice(ba, 1, 3), bytearray(b"bc"))
        empty = binary_slice(ba, 2, 1)
        self.assertEqual(empty, bytearray())
        self.assertIs(type(empty), bytearray)

    def test_subclasses_use_generic_path(self):
        b = BytesSubclass(b"abcdefgh")
        res = binary_slice(b, 1, 3)
        self.assertEqual(res, b"bc")
        self.assertIs(type(res), bytes)
        ba = ByteArraySubclass(b"abcdefgh")
        res = binary_slice(ba, 1, 3)
        self.assertEqual(res, bytearray(b"bc"))
        self.assertIs(type(res), bytearray)
        lst = ListSubclass(range(8))
        res = binary_slice(lst, 1, 3)
        self.assertEqual(res, [1, 2])
        self.assertIs(type(res), list)

    def test_index_method_bounds(self):
        for container in (bytes(b"abcdefgh"), bytearray(b"abcdefgh"),
                          list(range(8))):
            start = Index(1)
            stop = Index(5)
            self.assertEqual(binary_slice(container, start, stop),
                             generic_binary_slice(container, 1, 5))
            self.assertEqual(start.calls, 1)
            self.assertEqual(stop.calls, 1)
            start = Index(-3)
            stop = Index(10**20)
            self.assertEqual(binary_slice(container, start, stop),
                             generic_binary_slice(container, -3, 10**20))
            self.assertEqual(start.calls, 1)
            self.assertEqual(stop.calls, 1)

    def test_index_method_exception(self):
        for container in (bytes(b"abcdefgh"), bytearray(b"abcdefgh"),
                          list(range(8))):
            with self.assertRaisesRegex(RuntimeError, "boom"):
                binary_slice(container, RaisingIndex(), 3)
            with self.assertRaisesRegex(RuntimeError, "boom"):
                binary_slice(container, 1, RaisingIndex())

    def test_invalid_bound_types(self):
        msg = "slice indices must be integers or have an __index__ method"
        for container in (bytes(b"abcdefgh"), bytearray(b"abcdefgh"),
                          list(range(8))):
            with self.assertRaisesRegex(TypeError, msg):
                binary_slice(container, NotAnIndex(), 3)
            with self.assertRaisesRegex(TypeError, msg):
                binary_slice(container, 1, NotAnIndex())
            with self.assertRaisesRegex(TypeError, msg):
                binary_slice(container, "a", 3)
            with self.assertRaisesRegex(TypeError, msg):
                binary_slice(container, 1.5, 3)

    def test_custom_getitem(self):
        for start, stop in ((None, None), (1, 5), (-2, None), (5, 1),
                            (2**60, 10**20), (True, False), (True, True)):
            obj = RecordingGetItem()
            binary_slice(obj, start, stop)
            self.assertEqual(obj.calls, [slice(start, stop)])

    def test_array_module(self):
        a = array.array("d", [0.0, 1.5, 2.5, 3.5])
        self.assertEqual(binary_slice(a, 1, 3), array.array("d", [1.5, 2.5]))
        self.assertEqual(binary_slice(a, None, None), a)
        self.assertEqual(binary_slice(a, 3, 1), array.array("d"))


class StoreSliceTests(unittest.TestCase):

    def assert_store_matches(self, container, start, stop, value):
        expected = list(container)
        actual = list(container)
        try:
            generic_store_slice(expected, start, stop, value)
        except Exception as exc:
            with self.assertRaises(type(exc)) as cm:
                store_slice(actual, start, stop, value)
            self.assertEqual(str(cm.exception), str(exc))
        else:
            store_slice(actual, start, stop, value)
        self.assertEqual(actual, expected)

    def test_bounds_grid_matches_generic_path(self):
        base = list(range(8))
        for start in BOUNDS + FALLBACK_BOUNDS:
            for stop in BOUNDS + FALLBACK_BOUNDS:
                for value in ([], [99], [99, 98, 97], (99, 98), b"xy"):
                    with self.subTest(start=start, stop=stop, value=value):
                        self.assert_store_matches(base, start, stop, value)

    def test_insert_when_stop_before_start(self):
        a = list(range(8))
        store_slice(a, 5, 1, [99])
        self.assertEqual(a, [0, 1, 2, 3, 4, 99, 5, 6, 7])
        b = list(range(8))
        generic_store_slice(b, 5, 1, [99])
        self.assertEqual(a, b)

    def test_huge_bounds(self):
        a = list(range(8))
        store_slice(a, -(10**20), 10**20, [99])
        self.assertEqual(a, [99])
        a = list(range(8))
        store_slice(a, 10**20, -(10**20), [99])
        self.assertEqual(a, [0, 1, 2, 3, 4, 5, 6, 7, 99])
        a = list(range(8))
        store_slice(a, 10**20, 10**20, [99])
        self.assertEqual(a, [0, 1, 2, 3, 4, 5, 6, 7, 99])
        a = list(range(8))
        store_slice(a, -(10**20), -(10**20), [99])
        self.assertEqual(a, [99, 0, 1, 2, 3, 4, 5, 6, 7])

    def test_value_types(self):
        for value, expected in (
            ([1, 2], [1, 2]),
            ((1, 2), [1, 2]),
            ("xy", ["x", "y"]),
            ({1: "a", 2: "b"}, [1, 2]),
            (CustomIterable([1, 2]), [1, 2]),
            (iter([1, 2]), [1, 2]),
            ((x + 1 for x in range(3)), [1, 2, 3]),
        ):
            a = [0, 9, 9, 9, 4]
            store_slice(a, 1, 4, value)
            self.assertEqual(a, [0] + expected + [4])
        a = [0, 9, 9, 9, 4]
        seq = CustomSequence([1, 2])
        store_slice(a, 1, 4, seq)
        self.assertEqual(a, [0, 1, 2, 4])
        self.assertGreaterEqual(seq.calls, 2)

    def test_non_iterable_value(self):
        msg = "must assign iterable to extended slice"
        for value in (5, None, object()):
            a = [0, 1, 2]
            with self.assertRaisesRegex(TypeError, msg):
                store_slice(a, 1, 2, value)
            self.assertEqual(a, [0, 1, 2])
            with self.assertRaisesRegex(TypeError, msg):
                generic_store_slice(a, 1, 2, value)
            self.assertEqual(a, [0, 1, 2])

    def test_raising_iterable(self):
        a = [0, 1, 2]
        with self.assertRaisesRegex(ValueError, "boom"):
            store_slice(a, 1, 2, RaisingIterable())
        self.assertEqual(a, [0, 1, 2])

    def test_self_assignment(self):
        for start, stop in ((None, None), (0, 0), (1, 1), (8, 8), (2, 5),
                            (5, 2), (-3, -1), (-100, 100), (100, 200),
                            (0, 8), (8, 0), (True, False),
                            (2**60, -(2**60))):
            a = list(range(8))
            store_slice(a, start, stop, a)
            b = list(range(8))
            generic_store_slice(b, start, stop, b)
            self.assertEqual(a, b)
            self.assertEqual(len(a), len(b))

    def test_self_assignment_keeps_identity(self):
        a = [1, 2, 3]
        store_slice(a, None, None, a)
        self.assertEqual(a, [1, 2, 3])
        a = [1, 2, 3]
        store_slice(a, 0, 0, a)
        self.assertEqual(a, [1, 2, 3, 1, 2, 3])

    def test_mutation_during_iteration(self):
        a = list(range(8))

        def gen():
            yield "x"
            a.append("mutated")
            yield "y"

        store_slice(a, 1, 3, gen())
        self.assertEqual(a, [0, "x", "y", 3, 4, 5, 6, 7, "mutated"])

    def test_index_method_bounds(self):
        a = list(range(8))
        start = Index(1)
        stop = Index(5)
        store_slice(a, start, stop, [99])
        self.assertEqual(a, [0, 99, 5, 6, 7])
        self.assertEqual(start.calls, 1)
        self.assertEqual(stop.calls, 1)
        start = Index(-2)
        stop = Index(10**20)
        store_slice(a, start, stop, [98, 97])
        self.assertEqual(a, [0, 99, 5, 98, 97])
        self.assertEqual(start.calls, 1)
        self.assertEqual(stop.calls, 1)

    def test_index_method_exception(self):
        a = [0, 1, 2]
        with self.assertRaisesRegex(RuntimeError, "boom"):
            store_slice(a, RaisingIndex(), 2, [9])
        self.assertEqual(a, [0, 1, 2])
        with self.assertRaisesRegex(RuntimeError, "boom"):
            store_slice(a, 0, RaisingIndex(), [9])
        self.assertEqual(a, [0, 1, 2])

    def test_invalid_bound_types(self):
        msg = "slice indices must be integers or have an __index__ method"
        a = [0, 1, 2]
        with self.assertRaisesRegex(TypeError, msg):
            store_slice(a, NotAnIndex(), 2, [9])
        with self.assertRaisesRegex(TypeError, msg):
            store_slice(a, 0, NotAnIndex(), [9])
        self.assertEqual(a, [0, 1, 2])

    def test_other_containers(self):
        lst = ListSubclass(range(4))
        store_slice(lst, 1, 3, [9])
        self.assertEqual(lst, [0, 9, 3])
        self.assertIs(type(lst), ListSubclass)

        ba = bytearray(b"abcdefgh")
        store_slice(ba, 1, 3, b"XY")
        self.assertEqual(ba, bytearray(b"aXYdefgh"))
        store_slice(ba, 5, 2, b"Z")
        self.assertEqual(ba, bytearray(b"aXYdeZfgh"))
        ba = ByteArraySubclass(b"abcdefgh")
        store_slice(ba, 0, 2, b"XY")
        self.assertEqual(ba, bytearray(b"XYcdefgh"))
        self.assertIs(type(ba), ByteArraySubclass)

        a = array.array("d", [0.0, 1.5, 2.5, 3.5])
        store_slice(a, 1, 3, array.array("d", [9.5]))
        self.assertEqual(a, array.array("d", [0.0, 9.5, 3.5]))

        t = (0, 1, 2)
        with self.assertRaisesRegex(TypeError,
                                    "does not support item assignment"):
            store_slice(t, 0, 1, [9])
        b = b"abc"
        with self.assertRaisesRegex(TypeError,
                                    "does not support item assignment"):
            store_slice(b, 0, 1, b"x")

    def test_custom_setitem(self):
        for start, stop in ((None, None), (1, 5), (5, 1), (-2, None),
                            (2**60, 10**20), (True, False)):
            obj = RecordingSetItem()
            store_slice(obj, start, stop, [1, 2])
            self.assertEqual(obj.calls, [(slice(start, stop), [1, 2])])

    def test_non_iterable_leaves_list_untouched(self):
        a = [1, 2, 3]
        with self.assertRaises(TypeError):
            store_slice(a, 0, 3, 5)
        self.assertEqual(a, [1, 2, 3])


class StoreSliceRefcountTests(unittest.TestCase):

    @support.refcount_test
    @unittest.skipIf(support.Py_GIL_DISABLED, "needs GIL refcounts")
    def test_partial_overwrite_keeps_refcounts(self):
        shared = object()
        a = [shared, 1, 2]
        base = sys.getrefcount(shared)
        store_slice(a, 0, 1, [shared])
        self.assertEqual(sys.getrefcount(shared), base)
        self.assertIs(a[0], shared)
        store_slice(a, 0, 1, [shared, shared])
        self.assertEqual(sys.getrefcount(shared), base + 1)
        store_slice(a, 0, 2, [])
        # The list no longer holds a reference to shared.
        self.assertEqual(sys.getrefcount(shared), base - 1)
        self.assertEqual(a, [1, 2])

    @support.refcount_test
    @unittest.skipIf(support.Py_GIL_DISABLED, "needs GIL refcounts")
    def test_self_assignment_refcounts(self):
        shared = object()
        a = [shared, shared, 1]
        base = sys.getrefcount(shared)
        store_slice(a, None, None, a)
        self.assertEqual(sys.getrefcount(shared), base)
        self.assertEqual(len(a), 3)
        store_slice(a, 1, 3, a)
        self.assertEqual(sys.getrefcount(shared), base + 1)
        self.assertEqual(a, [shared, shared, shared, 1])
        store_slice(a, None, None, [])
        # Only the local variable keeps shared alive now.
        self.assertEqual(sys.getrefcount(shared), base - 2)

    @support.refcount_test
    @unittest.skipIf(support.Py_GIL_DISABLED, "needs GIL refcounts")
    def test_bytes_result_refcounts(self):
        b = b"x" * 10
        base = sys.getrefcount(b)
        for _ in range(10):
            self.assertIs(binary_slice(b, None, None), b)
            binary_slice(b, 1, 5)
            binary_slice(b, 5, 1)
        self.assertEqual(sys.getrefcount(b), base)
        ba = bytearray(b"x" * 10)
        base = sys.getrefcount(ba)
        for _ in range(10):
            binary_slice(ba, None, None)
            binary_slice(ba, 1, 5)
            binary_slice(ba, 5, 1)
        self.assertEqual(sys.getrefcount(ba), base)

    def test_removed_items_are_finalized(self):
        class Obj:
            pass

        o1, o2, o3 = Obj(), Obj(), Obj()
        w1, w2, w3 = weakref.ref(o1), weakref.ref(o2), weakref.ref(o3)
        a = [o1, o2, o3]
        del o1, o2, o3
        store_slice(a, 1, 2, [])
        support.gc_collect()
        self.assertIsNotNone(w1())
        self.assertIsNone(w2())
        self.assertIsNotNone(w3())
        store_slice(a, None, None, [])
        support.gc_collect()
        self.assertIsNone(w1())
        self.assertIsNone(w3())


if __name__ == "__main__":
    unittest.main()
