# SPDX-License-Identifier: Apache-2.0
import array as _array
import ctypes as _c
import os as _os

_NUMBERS = {"u8": _c.c_uint8, "u16": _c.c_uint16, "u32": _c.c_uint32, "u64": _c.c_uint64, "usize": _c.c_uint64,
            "i8": _c.c_int8, "i16": _c.c_int16, "i32": _c.c_int32, "i64": _c.c_int64, "isize": _c.c_int64, "f32": _c.c_float, "f64": _c.c_double}
_CODES = {"u8": "B", "u16": "H", "u32": "I", "u64": "Q", "usize": "Q", "i8": "b", "i16": "h", "i32": "i", "i64": "q", "isize": "q", "f32": "f", "f64": "d"}
_library = None


def _open():
    global _library
    if _library is None:
        _library = _c.CDLL(_os.environ.get(_WHERE) or _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), _FILE))
    return _library


def _number(name, kind, value):
    if kind == "bool":
        if not isinstance(value, bool):
            raise TypeError("%s has to be True or False" % name)
        return _c.c_bool(value)
    if kind in ("f32", "f64"):
        return _NUMBERS[kind](value)
    value = value.__index__() if hasattr(value, "__index__") else None
    if value is None:
        raise TypeError("%s has to be a whole number" % name)
    bits = 8 * _c.sizeof(_NUMBERS[kind])
    low = -(1 << bits - 1) if kind[0] == "i" else 0
    if not low <= value < low + (1 << bits):
        raise OverflowError("%s has to be from %d to %d" % (name, low, low + (1 << bits) - 1))
    return _NUMBERS[kind](value)


def _view(name, kind, value, writable):
    view = memoryview(value)
    if kind == "u8" and view.format in ("b", "c", "B") and view.contiguous:
        view = view.cast("B")
    if view.ndim != 1 or not view.contiguous or view.itemsize != _c.sizeof(_NUMBERS[kind]) or view.format[-1:] not in ("BHILQ" if kind[0] == "u" else "bhilq" if kind[0] == "i" else _CODES[kind]):
        raise TypeError("%s has to be one plain row of %s" % (name, kind))
    if writable and view.readonly:
        raise TypeError("%s is written to, so it can't be read-only" % name)
    return view


def _door(name, symbol, parameters, result, ways=(), limits="", doc=""):
    """A function of the library. Rattle gets copies of whatever could change during the call, so no two arguments overlap there."""
    def call(*given):
        if len(given) != len(parameters):
            raise TypeError("%s() takes %d arguments (%s), not %d" % (name, len(parameters), ", ".join(it for it, _ in parameters), len(given)))
        passed, back, keep = [], [], []
        for (what, kind), value in zip(parameters, given):
            if kind[0] != "&":
                passed.append(_number(what, kind, value))
                continue
            writable, kind = kind.startswith("&mut"), kind[kind.index("[") + 1:-1]
            if type(value) is bytes and kind == "u8" and not writable:
                keep.append(value)  # bytes never change, so they need no copy
                passed += [_c.cast(_c.c_char_p(value), _c.c_void_p), _c.c_uint64(len(value))]
                continue
            view = _view(what, kind, value, writable)
            count = len(view)
            own = (_NUMBERS[kind] * max(count, 1))()
            _c.memmove(own, view.tobytes(), view.nbytes)
            if writable:
                back.append((view, own))
            keep.append(own)
            passed += [_c.cast(own, _c.c_void_p), _c.c_uint64(count)]
        told = _c.c_uint32(0xffffffff)
        function = getattr(_open(), symbol)
        function.restype = {"bool": _c.c_bool, "()": None}.get(result) or _NUMBERS.get(result)
        found = function(*passed + [_c.byref(told)])
        if told.value == 1:
            raise ValueError("%s() needs %s" % (name, limits))
        for view, own in back:
            view.cast("B")[:] = memoryview(own).cast("B")[:view.nbytes]
        if told.value == 0:
            return found
        if told.value - 2 >= len(ways):
            raise SystemError("%s() gave an answer that its door doesn't have" % name)
        way = ways[told.value - 2]
        if way is None:
            return None
        raise way(name + "()")
    call.__name__ = call.__qualname__ = name
    call.__doc__ = doc
    return call
