#ifndef Py_INTERNAL_SLICEOBJECT_H
#define Py_INTERNAL_SLICEOBJECT_H
#ifdef __cplusplus
extern "C" {
#endif

#ifndef Py_BUILD_CORE
#  error "this header requires Py_BUILD_CORE define"
#endif


/* runtime lifecycle */

PyAPI_FUNC(PyObject *)
_PyBuildSlice_ConsumeRefs(PyObject *start, PyObject *stop, PyObject *step);

// Return 1 if *v* can be used as a slice index without calling user code,
// i.e. it is Py_None or an exact compact int.
static inline int
_PySliceIndex_IsCompactOrNone(PyObject *v)
{
    return Py_IsNone(v) ||
           (PyLong_CheckExact(v) && _PyLong_IsCompact((PyLongObject *)v));
}

#ifdef __cplusplus
}
#endif
#endif /* !Py_INTERNAL_SLICEOBJECT_H */
