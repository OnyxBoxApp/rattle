# SPDX-License-Identifier: Apache-2.0
"""Tests the bridge. `run.py make FOLDER` builds the modules and their stand-in, and `run.py test FOLDER` uses them."""
import array
import os
import random
import subprocess
import sys
import threading
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
WRONG, ASKED = [], [0]


def check(name, got, want):
    ASKED[0] += 1
    if got != want or type(got) is not type(want):
        WRONG.append("%s: got %r, not %r" % (name, got, want))


def fails(name, kind, function, *given):
    ASKED[0] += 1
    try:
        got = function(*given)
    except Exception as it:
        if type(it) is not kind:
            WRONG.append("%s: %r, not %s" % (name, it, kind.__name__))
    else:
        WRONG.append("%s: gave %r, and no %s" % (name, got, kind.__name__))


def test_maker():
    sys.path.insert(0, os.path.dirname(HERE))
    import bridge
    files, passed, left_out = bridge.make(bridge.Library(HERE + "/kinds.rt", "kinds", []), "//kinds", None)
    check("passed on", passed, "same_u8 same_i8 same_u64 same_i64 same_bool same_f64 same_f32 sum double first pick swap mend small powers numbers below only".split())
    check("left out", [it for it, _ in left_out], "less spec either memory signed element generic row holds text unsafe_ told_ may".split())
    front = files["front/src/lib.rt"]
    body = {it.split("(")[0]: it for it in front.split("pub fn ")[1:]}
    for name, line in [("small", "let Some(n1) = (b as usize).checked_mul(3)"), ("small", "(a as usize).checked_add(n1)"), ("small", "n2.checked_add(1)"), ("small", "if !(n3 <= 200)"),
                       ("small", "if !((a as usize) != 0)"), ("powers", "if !((a as usize) < 1048576)"), ("powers", "if !(16 <= (a as usize))"), ("numbers", "let Some(n1) = a.checked_add(16)"),
                       ("below", "if !(a < 7)"), ("only", "if !(a == true)"), ("pick", "if !(at < row.len())"), ("swap", "if !(a.len() == b.len())")]:
        check("%s has %s" % (name, line), line in body[name], True)
    return files


def make(folder):
    kinds = test_maker()["kinds.py"]
    with open(os.path.join(folder, "kinds.py"), "w", encoding="utf-8") as file:
        file.write(kinds)
    for name in ("zip", "kinds"):
        subprocess.run(["cc", "-shared", "-fPIC", "-O1", "-o", os.path.join(folder, name + "_door.so"), HERE + "/stand_in.c", "-lz"], check=True)


def test_kinds():
    import kinds as k
    for kind, low, high in (("u8", 0, 255), ("i8", -128, 127), ("u64", 0, 2 ** 64 - 1), ("i64", -2 ** 63, 2 ** 63 - 1)):
        same = getattr(k, "same_" + kind)
        for it in (low, high, 0, 1, high - 1):
            check(kind, same(it), it)
        for it in (low - 1, high + 1, 2 ** 70, -2 ** 70):
            fails("%s of %d" % (kind, it), OverflowError, same, it)
        for it in ("1", 1.0, None, b"1"):
            fails("%s of %r" % (kind, it), TypeError, same, it)
    check("bool", (k.same_bool(True), k.same_bool(False)), (True, False))
    fails("a bool of 1", TypeError, k.same_bool, 1)
    check("floats", (k.same_f64(0.1), k.same_f32(0.5), k.same_f64(3)), (0.1, 0.5, 3.0))
    check("a row", k.sum(array.array("I", [1, 2, 2 ** 32 - 1])), 2)
    check("an empty row", k.sum(array.array("I")), 0)
    fails("a row of another width", TypeError, k.sum, array.array("H", [1]))
    fails("a row of another sign", TypeError, k.sum, array.array("i", [1]))
    fails("a list", TypeError, k.sum, [1])
    fails("bytes for a row of u32", TypeError, k.sum, b"abcd")
    row = array.array("h", [1, -2, 20000])
    check("double", (k.double(row), list(row)), (None, [2, -4, 40000 - 65536]))
    check("first", (k.first(b"ab"), k.first(b"")), (97, None))
    check("pick", k.pick(b"abc", 2), 99)
    fails("pick, past the end", ValueError, k.pick, b"abc", 3)
    fails("too few", TypeError, k.pick, b"abc")
    fails("too many", TypeError, k.pick, b"abc", 1, 1)
    a, b = bytearray(b"abc"), bytearray(b"xyz")
    k.swap(a, b)
    check("swap", (a, b), (bytearray(b"xyz"), bytearray(b"abc")))
    fails("swap, of two lengths", ValueError, k.swap, a, bytearray(2))
    check("nothing is written when a limit is broken", a, bytearray(b"xyz"))
    whole = bytearray(b"abcdef")
    k.swap(memoryview(whole)[0:4], memoryview(whole)[2:6])  # they overlap, and Rattle sees copies
    check("overlapping", whole, bytearray(b"cdabcd"))
    fails("every second byte", TypeError, k.first, memoryview(b"abcd")[::2])
    fails("a read-only output", TypeError, k.swap, b"abc", a)


def test_zip(seconds=0):
    import zip as z
    random.seed(1)
    samples = [b"", b"a", b"abc" * 9999, bytes(range(256)) * 300, bytes(70000), random.getrandbits(8 * 65536).to_bytes(65536, "little")]
    samples += [bytes(random.choice(b"ab \n") for _ in range(random.randrange(3000))) for _ in range(40)]
    for data in samples:
        for level in (0, 1, 6, 9, 10):
            packed = z.pack(data, level)
            check("zlib reads what we pack", zlib.decompress(packed), data)
            check("we read what we pack", z.unpack(packed), data)
        check("we read what zlib packs", z.unpack(zlib.compress(data, 9)), data)
    data = samples[2]
    packed = z.pack(data)
    for given in (bytearray(data), memoryview(data), array.array("B", data)):
        check("another kind of bytes", z.unpack(z.pack(given)), data)
    check("exactly the limit", z.unpack(packed, len(data)), data)
    fails("over the limit", ValueError, z.unpack, packed, len(data) - 1)
    for broken in (b"", b"x", packed[:-1], packed[:20], b"\x00" + packed[1:], packed[:-1] + bytes([packed[-1] ^ 1])):
        fails("a broken stream", z.Invalid, z.unpack, broken)
    check("Invalid is an Error", issubclass(z.Invalid, z.Error), True)
    fails("level 256", OverflowError, z.pack, data, 256)
    fails("text", TypeError, z.pack, "text")
    fails("too little room", ValueError, z.compress, data, 6, bytearray(5))
    fails("a length that is too large", ValueError, z.compress_bound, 2 ** 63)
    check("the largest length", z.compress_bound(0), 11)
    check("the contract is in the help", "twin.decode (take result out.new) ≡ Some data.now" in z.compress.__doc__, True)
    for _ in range(3000):  # a changed byte gives Invalid, and never anything else
        cut = bytearray(zlib.compress(samples[-1]))
        cut[random.randrange(len(cut))] ^= 1 << random.randrange(8)
        try:
            same = z.unpack(cut) == samples[-1] or zlib.decompress(cut) == z.unpack(cut)
        except z.Invalid:
            same = True
        ASKED[0] += 1
        if not same:
            WRONG.append("a changed byte gave other data")
    bad = []

    def work(n):
        mine = bytes([n]) * 5000 + samples[7 + n]
        for _ in range(200):
            if z.unpack(z.pack(mine)) != mine:
                bad.append(n)
    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    [it.start() for it in threads]
    [it.join() for it in threads]
    check("eight threads", bad, [])


def main():
    if sys.argv[1] == "make":
        make(sys.argv[2])
    else:
        sys.path.insert(0, sys.argv[2])
        sys.dont_write_bytecode = True
        if "zip-only" not in sys.argv:
            test_kinds()
        test_zip()
    print("Python %s: %d checks, %d wrong" % (sys.version.split()[0], ASKED[0], len(WRONG)))
    print("\n".join("  " + it[:300] for it in WRONG[:15]))
    return bool(WRONG)


if __name__ == "__main__":
    sys.exit(main())
