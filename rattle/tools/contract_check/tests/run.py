#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Checks contract_check.py on small crates, one folder of them for each check.

    python3 tests/run.py

In a folder `bad`, a comment `WARN: name` says that the next line gets that warning. Nothing else
may get one, and a folder whose name begins with `honest` may get none at all.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.dont_write_bytecode = True
import contract_check  # noqa: E402

_WARN = re.compile(r"^\s*(?://|--) WARN: ([\w-]+)$")


def expected(folder):
    wanted = set()
    for path in contract_check.files_below([folder]):
        with open(path, encoding="utf-8", newline="") as file:
            for number, line in enumerate(file.read().split("\n"), 1):
                found = _WARN.match(line)
                if found:
                    wanted.add((path, number + 1, found.group(1)))
    return wanted


def main():
    failures = []
    checked = warnings = 0
    for name in contract_check.CHECKS:
        folders = sorted(os.listdir(os.path.join(HERE, name))) if os.path.isdir(os.path.join(HERE, name)) else []
        if "bad" not in folders or "honest" not in folders:
            failures.append(f"{name}: needs a folder `bad` and a folder `honest`")
        for folder in folders:
            path = os.path.join(HERE, name, folder)
            wanted = expected(path)
            got, errors, _ = contract_check.run([path], jobs=1)
            seen = {(w.path, w.line, w.check) for w in got}
            checked += 1
            warnings += len(wanted)
            here = os.path.relpath(path, HERE)
            if folder == "bad" and name not in {check for _, _, check in wanted}:
                failures.append(f"{here}: asks for no warning `{name}`")
            if folder != "bad" and wanted:
                failures.append(f"{here}: an honest crate can't ask for a warning")
            for file, line, check in sorted(wanted - seen):
                failures.append(f"{os.path.relpath(file, HERE)}:{line}: missed: {check}")
            for file, line, check in sorted(seen - wanted):
                failures.append(f"{os.path.relpath(file, HERE)}:{line}: false alarm: {check}")
            failures += [f"{file}: {error}" for file, error in errors]
    for failure in failures:
        print(failure)
    print(f"{checked} crates, {warnings} warnings wanted, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
