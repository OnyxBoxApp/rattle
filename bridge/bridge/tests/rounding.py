# SPDX-License-Identifier: Apache-2.0
"""Compares each function of `rounding` with the exact value, from Python's own Decimal, at random arguments. `rounding.py FOLDER`"""
import random
import struct
import sys
from decimal import Decimal, getcontext

sys.path.insert(0, sys.argv[1])
getcontext().prec = 60
half = lambda a, b: (a + b) / 2
root = lambda x: x.sqrt()
EXACT = {
    "exp": lambda x: x.exp(), "exp2": lambda x: (x * Decimal(2).ln()).exp(), "exp_m1": lambda x: x.exp() - 1,
    "ln": lambda x: x.ln(), "log2": lambda x: x.ln() / Decimal(2).ln(), "log10": lambda x: x.log10(), "ln_1p": lambda x: (1 + x).ln(),
    "sinh": lambda x: half(x.exp(), -(-x).exp()), "cosh": lambda x: half(x.exp(), (-x).exp()), "tanh": lambda x: 1 - 2 / ((2 * x).exp() + 1),
    "asinh": lambda x: (x + root(x * x + 1)).ln(), "acosh": lambda x: (x + root(x * x - 1)).ln(), "atanh": lambda x: ((1 + x) / (1 - x)).ln() / 2,
}
RANGES = {"ln": (1e-9, 1e9), "log2": (1e-9, 1e9), "log10": (1e-9, 1e9), "ln_1p": (-0.99, 1e6), "acosh": (1.001, 1e6), "atanh": (-0.99, 0.99)}


def nearest(value):
    """The f32 nearest to a Decimal, by comparing it with the two that lie around it."""
    bits = struct.unpack("<I", struct.pack("<f", float(value)))[0]
    near = [struct.unpack("<f", struct.pack("<I", it))[0] for it in (bits - 1, bits, bits + 1) if 0 <= it < 2 ** 32]
    return min((it for it in near if it == it), key=lambda it: abs(Decimal(it) - value))


def main():
    import rounding
    random.seed(5)
    wrong = asked = 0
    for name, exact in EXACT.items():
        low, high = RANGES.get(name, (-20, 20))
        for _ in range(1500):
            x = struct.unpack("<f", struct.pack("<f", random.uniform(low, high)))[0]
            asked += 1
            got, want = getattr(rounding, name)(x), nearest(exact(Decimal(x)))
            if got != want:
                wrong += 1
                if wrong < 9:
                    print("  %s(%r): got %r, and the nearest is %r" % (name, x, got, want))
    print("Python %s: rounding, %d checks, %d wrong" % (sys.version.split()[0], asked, wrong))
    return bool(wrong)


sys.exit(main())
