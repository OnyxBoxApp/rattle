#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Breaks a copy of contract_check.py in one place at a time, and checks that run.py notices.

    python3 tests/break_it.py
"""

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# What breaks, the text to replace, and what to put there. The text has to occur exactly once.
BREAKS = [
    ("a suffix is no longer seen", 'if _SUFFIX.match(name) or _SIGNED', 'if _SIGNED'),
    ("a path is no longer seen", 'elif "::" in name.strip(":"):', "elif False:"),
    ("constants are forgotten", "elif name in known.constants or", "elif"),
    ("a used parameter is reported", "if name in parameters and name not in clause.text.names(*bound.scope):", "if name in parameters:"),
    ("other cases are not looked at", "return matched and bool(", "return bool("),
    ("imports of a clause are not read", 'if clause.kind == "import":\n                self._import(clause.text)', "if False:\n                pass"),
    ("glued operators pass", 'elif _GLUED.match(name) and "◌" not in name:', "elif False:"),
    ("modules are not told apart", "(function.module, name[1]) in own", "name[1] in roots"),
    ("a renamed trait passes", "parts[1] in file.aliases and", "False and"),
    ("every clause is a closure's", 'if function.is_closure and parts[0] == "Self":', 'if parts[0] == "Self":'),
    ("a field `new` is a last value", 'rest.split(".")[0].strip("«»")', 'rest.split(".")[-1].strip("«»")'),
    ("every type is a cell", 'and words[head] in _CELLS else None', "else None"),
    ("`#[partial]` is ignored", 'if replaces and lost and "partial" not in function.attributes:', "if replaces and lost:"),
    ("`always io` is ignored", "not has_always and not _says_which(clause)", "not _says_which(clause)"),
    ("`#[unconfined]` is ignored", 'and "unconfined" not in function.attributes', ""),
    ("a trait's methods all have bodies", 'elif path in bare and', "elif False and"),
    ("a tab counts as a space", "for tok in toks:\n        if tok.kind == \"odd\" and", "for tok in toks:\n        if False and"),
    ("assembly is read as code", 'if last.kind == "text" and back(2).text == "for":', "if False:"),
    ("rho is a Latin letter", '"p": "р"', '"p": "рρ"'),
    ("a comment is read as text", 'if text.startswith("--", at) and', "if False and"),
    ("nested comments end early", "depth, at = depth + 1, a + 2", "depth, at = depth, a + 2"),
]


def main():
    unnoticed = 0
    with open(os.path.join(HERE, os.pardir, "contract_check.py"), encoding="utf-8") as file:
        whole = file.read()
    with tempfile.TemporaryDirectory() as folder:
        shutil.copytree(HERE, os.path.join(folder, "tests"))
        for what, old, new in BREAKS:
            if whole.count(old) != 1:
                print(f"NOT APPLIED   {what}: its text occurs {whole.count(old)} times")
                unnoticed += 1
                continue
            with open(os.path.join(folder, "contract_check.py"), "w", encoding="utf-8") as file:
                file.write(whole.replace(old, new))
            test = [sys.executable, os.path.join(folder, "tests", "run.py")]
            done = subprocess.run(test, capture_output=True, text=True)
            lines = done.stdout.strip().split("\n")
            says_so = done.returncode == 1 and len(lines) > 1
            unnoticed += not says_so
            print(f"{'noticed' if says_so else 'NOT NOTICED':13} {what}: {lines[0] or done.stderr[-200:]}")
    print(f"{len(BREAKS)} breaks, {unnoticed} not noticed")
    return 1 if unnoticed else 0


if __name__ == "__main__":
    sys.exit(main())
