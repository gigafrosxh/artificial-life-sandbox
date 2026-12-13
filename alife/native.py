"""Optional native kernel shared by the released and source distributions."""

import ctypes
import sys
from pathlib import Path

import numpy as np

LIBRARY = {"win32": "lif.dll", "darwin": "liblif.dylib"}.get(sys.platform, "liblif.so")
PATH = Path(__file__).with_name(LIBRARY)


def _array(dtype, writable=False):
    flags = ("C_CONTIGUOUS", "ALIGNED", "WRITEABLE") if writable else ("C_CONTIGUOUS", "ALIGNED")
    return np.ctypeslib.ndpointer(dtype=dtype, ndim=1, flags=flags)


def _load():
    if not PATH.is_file():
        return None
    pointer = ctypes.CDLL(str(PATH)).alife_lif_tick
    float_out, int_out = _array(np.float32, True), _array(np.int64, True)
    int32 = _array(np.int32)
    pointer.argtypes = [
        ctypes.c_size_t, ctypes.c_int64, float_out, float_out, int_out, _array(np.int64),
        int32, int32, _array(np.float32), float_out, int32, ctypes.c_size_t, int32,
        ctypes.c_size_t, _array(np.int32, True), ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_double,
    ]
    pointer.restype = ctypes.c_size_t
    return pointer


tick_native = _load()
