# SPDX-License-Identifier: Apache-2.0
"""Packs every package of a site-packages folder that is under 12 MB (or MEGABYTES) with all its needs, imports each from the pack, and compares with a plain import.

  sweep.py PYTHON SITE_PACKAGES OUT_FOLDER [MEGABYTES]

It fails if a package works plainly, and not from the pack.
"""
import concurrent.futures
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fixed_python as f

TRY = "import sys, importlib\nfor name in sys.argv[1:]:\n    importlib.import_module(name)\nprint('fine', len(sys.argv) - 1)\n"


def main():
    python, folder, out = sys.argv[1:4]
    most = float(sys.argv[4]) if len(sys.argv) > 4 else 12
    version = subprocess.run([python, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
    every = {it.name: it for it in f.in_folder(folder)}
    needs, skipped = {}, {}
    for name, it in sorted(every.items()):
        try:
            plan = f.Plan([name], [folder], version)
        except (f.Trouble, f.versions.BadVersion) as why:
            skipped[name] = str(why)
            continue
        size = sum(os.path.getsize(os.path.join(folder, one)) for unit in plan.units.values() for one in unit.names)
        if size > most * 1e6:
            skipped[name] = "%d MB" % (size / 1e6)
        elif it.tops():
            needs[name] = sorted(it.tops())
    os.makedirs(os.path.join(out, "app"), exist_ok=True)
    with open(os.path.join(out, "app", "tries.py"), "w") as file:
        file.write(TRY)
    path = os.path.join(out, "all.pyz")
    raw, size = f.pack(f.Plan(sorted(needs), [folder], version), "tries", os.path.join(out, "app"), path)
    env = dict(os.environ, FIXED_PYTHON_CACHE=os.path.join(out, "cache"), PYTHONDONTWRITEBYTECODE="")

    def one(name):
        plain = subprocess.run([python, "-B", "-c", TRY.replace("import sys,", "import sys; sys.path.insert(0, %r)\nimport" % folder)] + needs[name], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=60)
        packed = subprocess.run([python, path] + needs[name], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env, timeout=60)
        return name, plain, packed
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        done = list(pool.map(one, needs))
    both = [n for n, a, b in done if a.returncode == b.returncode == 0]
    neither = [n for n, a, b in done if a.returncode and b.returncode]
    print("%s: %d packages tried, %d fine both ways, %d fail both ways %s, %d not tried %s. %.1f MB in %.1f MB" % (
        version, len(done), len(both), len(neither), neither, len(skipped), json.dumps(skipped)[:900], raw / 1e6, size / 1e6))
    broken = 0
    for name, a, b in done:
        broken += a.returncode == 0 != b.returncode
        if bool(a.returncode) != bool(b.returncode):
            print("  %s: %s only. %s" % (name, "plain" if b.returncode else "packed", " | ".join((b if b.returncode else a).stderr.strip().splitlines()[-4:])[:500]))

    return bool(broken)


sys.exit(main())
