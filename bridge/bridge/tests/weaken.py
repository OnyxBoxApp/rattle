# SPDX-License-Identifier: Apache-2.0
"""Copies a front crate, each time without one of its checks. None of the copies may build, since a proof needs the check. `weaken.py FRONT OUT`

It prints the name of each copy. A check that the library's own contract doesn't need could be left out, so only those that it does are listed here."""
import os
import re
import sys

NEEDED = {
    # The longest length has to fit twice in 64 bits.
    "bound": ("compress_bound", re.compile(r"    let Some\(n1\) = len\.checked_mul\(2\) else \{\n        return None;\n    \};\n")),
    # The output needs room for the longest stream.
    "room": ("compress", re.compile(r"    if !\(n3 <= out\.len\(\)\) \{\n        return None;\n    \}\n")),
}


def main():
    front, out = sys.argv[1:]
    with open(os.path.join(front, "src", "lib.rt"), encoding="utf-8") as file:
        source = file.read()
    with open(os.path.join(front, "BUILD.bazel"), encoding="utf-8") as file:
        build = file.read()
    for name, (function, check) in NEEDED.items():
        weaker, count = check.subn("", source)
        if count != 1:
            sys.exit("%s: the check in `%s` was found %d times, not once" % (name, function, count))
        os.makedirs(os.path.join(out, name, "src"))
        with open(os.path.join(out, name, "src", "lib.rt"), "w", encoding="utf-8") as file:
            file.write(weaker)
        with open(os.path.join(out, name, "BUILD.bazel"), "w", encoding="utf-8") as file:
            file.write(build.replace("zip_front", "zip_without_" + name))
        print(name)


main()
