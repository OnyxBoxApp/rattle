#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Packs these tools with themselves: `build.py -o FILE.pyz` gives one file that has `plan`, `pack` and `bridge`."""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fixed_python"))
import fixed_python

START = '''"""One file for two jobs. `plan` and `pack` put a Python program and all that it needs in one file. `bridge` makes a Python module from a Rattle library."""
import sys


def main():
    if sys.argv[1:2] == ["bridge"]:
        import bridge
        return bridge.main(sys.argv[2:])
    if sys.argv[1:2] in (["plan"], ["pack"]):
        import fixed_python
        return fixed_python.main(sys.argv[1:])
    print(__doc__ + "\\n\\nAdd --help after plan, pack or bridge.")
    return 0 if sys.argv[1:] in ([], ["--help"], ["-h"]) else 2
'''


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "-o":
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory() as app:
        for name in ("fixed_python/fixed_python.py", "fixed_python/runtime.py", "fixed_python/versions.py", "bridge/bridge.py", "bridge/door.py", "bridge/contract_check.py"):
            shutil.copy(os.path.join(HERE, name), app)
        with open(os.path.join(app, "start.py"), "w") as file:
            file.write(START)
        raw, size = fixed_python.pack(fixed_python.Plan([], [], "3.12"), "start:main", app, sys.argv[2])
    print("%s: %s bytes, from %s" % (sys.argv[2], format(size, ","), format(raw, ",")))


if __name__ == "__main__":
    main()
