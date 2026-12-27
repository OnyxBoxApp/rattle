#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Packs a Python program and all that it needs into one small file.

  fixed_python.py plan  NEED.. --from FOLDER..
  fixed_python.py pack  NEED.. --from FOLDER.. --start MODULE[:FUNCTION] [--app FOLDER] -o PROGRAM.pyz

NEED is a requirement, such as `rich>=13`. A FOLDER is a site-packages folder, or has wheels.
Where two packages need different versions of a third, each gets its own. README.md has the details.
"""
import argparse
import concurrent.futures
import csv
import glob
import hashlib
import io
import json
import lzma
import os
import re
import sys
import zipfile

import versions
from versions import Range, Requirement, Version, normal

HERE = os.path.dirname(os.path.abspath(__file__))
_NATIVE = re.compile(r"\.(so|pyd|dylib|dll)$|\.so\.")
_TAG = re.compile(r"\.(?:cpython-|cp)(\d)(\d+)")


class Trouble(Exception):
    pass


class Found:
    """A version of a package that is on this machine, installed or as a wheel."""

    def __init__(self, info, list_names, read):
        self.info, self._list, self._names, self.read = info, list_names, None, read
        text = read(info + "/METADATA").decode("utf-8", "replace")
        head = text.split("\n\n", 1)[0].splitlines()
        fields = [line.partition(":")[::2] for line in head if ":" in line and line[:1].strip()]
        first = {}
        for key, value in fields:
            first.setdefault(key.lower(), value.strip())
        self.name, self.version = normal(first["name"]), Version(first["version"])
        self.python = Range(first.get("requires-python", ""))
        self.needs = [Requirement(value.strip()) for key, value in fields if key.lower() == "requires-dist"]
        self.key = "%s-%s" % (self.name, self.version)

    @property
    def names(self):
        if self._names is None:
            self._names = self._list()
        return self._names

    @property
    def native(self):
        return [it for it in self.names if _NATIVE.search(it)]

    @property
    def tags(self):
        return {"%s.%s" % found.groups() for found in map(_TAG.search, self.native) if found}

    def fits(self, python):
        return Version(python + ".99") in self.python and (not self.tags or python in self.tags)

    def tops(self):
        """The names that it can be imported by."""
        found = set()
        for name in self.names:
            first, _, rest = name.partition("/")
            if rest:
                if not first.endswith((".dist-info", ".data", ".libs")) and first not in (".dylibs", "__pycache__") and first.isidentifier():
                    if any(name.endswith(it) for it in (".py", ".so", ".pyd")):
                        found.add(first)
            elif first.endswith(".py"):
                found.add(first[:-3])
            elif _NATIVE.search(first):
                found.add(first.split(".")[0])
        return found


def _keeps(name, whole):
    if name.startswith(("../", "/")) or "__pycache__" in name or name.endswith((".pyc", "/py.typed", "/RECORD", "/INSTALLER", "/REQUESTED", "/direct_url.json")):
        return False
    return whole or not name.endswith((".pyi", ".pxd", ".pyx"))


def in_folder(folder):
    for info in sorted(glob.glob(glob.escape(folder) + "/*.dist-info")):
        record = info + "/RECORD"
        if not os.path.isfile(record) or not os.path.isfile(info + "/METADATA"):
            continue

        def names(record=record):
            with open(record, encoding="utf-8", newline="") as file:
                every = [row[0].replace(os.sep, "/") for row in csv.reader(file) if row]
            return [it for it in every if not it.startswith(("../", "/")) and os.path.isfile(os.path.join(folder, *it.split("/")))]

        def read(name):
            with open(os.path.join(folder, *name.split("/")), "rb") as file:
                return file.read()
        yield Found(os.path.basename(info), names, read)
    for path in sorted(glob.glob(glob.escape(folder) + "/*.whl")):
        wheel = zipfile.ZipFile(path)
        names = [it for it in wheel.namelist() if not it.endswith("/")]
        info = next(it.split("/")[0] for it in names if it.split("/")[0].endswith(".dist-info"))
        moved = {re.sub(r"^[^/]+\.data/(?:purelib|platlib)/", "", it): it for it in names if not re.match(r"[^/]+\.data/(?!purelib|platlib)", it)}
        yield Found(info, lambda moved=moved: list(moved), lambda name, wheel=wheel, moved=moved: wheel.read(moved[name]))


class Plan:
    """Which version each package gets. One is shared wherever some version suits everyone."""

    def __init__(self, needs, folders, python):
        self.python = python
        self.about = dict(versions.about_this_python(), python_version=python, python_full_version=python + ".0")
        every, self.known, unfit = {}, {}, {}
        for folder in folders:
            if not os.path.isdir(folder):
                raise Trouble("there is no folder %s" % folder)
            for it in in_folder(folder):
                every.setdefault(it.name, []).append(it)

        def look(name):
            if name not in self.known:
                self.known[name], unfit[name] = {}, {}
                for it in every.get(name, []):
                    (self.known if it.fits(python) else unfit)[name].setdefault(it.version, it)
            return self.known[name]
        self.look = look
        self.roots = [Requirement(it) for it in needs]
        self.gives = {}  # (who asks, the package) -> what it gets
        for _ in range(100):
            before = self.gives
            self._choose(unfit)
            if self.gives == before:
                break
        else:
            raise Trouble("the choice of versions doesn't settle")
        self.units = {it.key: it for it in self.gives.values()}
        self.split = {}
        for it in self.units.values():
            self.split.setdefault(it.name, []).append(it)
        self.split = {name: sorted(them, key=lambda it: it.version) for name, them in self.split.items() if len(them) > 1}

    def _asked(self):
        """Each package that is needed, with who asks for it and how."""
        asked, seen, todo = {}, set(), [("", it) for it in self.roots if it.applies(self.about)]
        while todo:
            who, need = todo.pop()
            asked.setdefault(need.name, []).append((who, need))
            got = self.gives.get((who, need.name))
            if got is None or (got.key, need.extras) in seen:
                continue
            seen.add((got.key, need.extras))
            todo += [(got.key, it) for it in got.needs if it.applies(self.about, need.extras) and it.name != got.name]
        return asked

    def _choose(self, unfit):
        gives = {}
        for name, askers in self._asked().items():
            left = list(askers)
            while left:
                best = None
                for version, it in sorted(self.look(name).items(), reverse=True, key=lambda pair: pair[0]):
                    pleased = [who for who in left if version in who[1].range]
                    rank = (len({who for who, _ in pleased}), not version.is_early)
                    if pleased and (best is None or rank > best[0]):
                        best = rank, it, pleased
                if best is None:
                    who, need = left[0]
                    have = ", ".join(map(str, sorted(self.known.get(name, {})))) or "none"
                    other = ", ".join(map(str, sorted(unfit.get(name, {}))))
                    raise Trouble("%s needs `%s`. Here: %s%s" % (who or "the program", need, have, ", and not for Python %s: %s" % (self.python, other) if other else ""))
                # One package can ask twice, with different markers. It gets one version, which suits both.
                pleased = {who for who, _ in best[2]}
                for who in pleased:
                    if any(best[1].version not in need.range for other, need in askers if other == who):
                        raise Trouble("%s asks for %s twice, and no version suits both" % (who or "the program", name))
                    gives[who, name] = best[1]
                left = [it for it in left if it[0] not in pleased]
        self.gives = gives

    def seen_from(self, key):
        """For a package, or "" for the program: the nearest version of each package that it can reach."""
        near, row = {}, [key]
        if key:
            near[self.units[key].name] = key
        done = set()
        while row:
            after = []
            for who in row:
                if who in done:
                    continue
                done.add(who)
                for (asker, name), it in sorted(self.gives.items(), key=lambda pair: pair[0]):
                    if asker == who:
                        near.setdefault(name, it.key)
                        after.append(it.key)
            row = after
        return near

    def tell(self):
        lines = ["%d packages for Python %s" % (len(self.units), self.python)]
        for name, them in sorted(self.split.items()):
            lines.append("%s: %d versions, since no one version suits everyone" % (name, len(them)))
            for it in them:
                askers = sorted(who or "the program" for (who, what), got in self.gives.items() if got is it)
                lines.append("  %s for %s" % (it.version, ", ".join(askers)))
        return lines


def program(folder):
    """The program's own files."""
    for root, folders, files in os.walk(folder):
        folders[:] = sorted(it for it in folders if it != "__pycache__" and not it.startswith("."))
        for name in sorted(files):
            path = os.path.join(root, name)
            inside = os.path.relpath(path, folder).replace(os.sep, "/")
            if _keeps(inside, True) and not name.startswith("."):
                with open(path, "rb") as file:
                    yield inside, file.read()


def pack(plan, start, app, out, risky=False):
    contents, tops = {"app": dict(program(app)) if app else {}}, {}
    infos = {"app": ""}
    for key, it in sorted(plan.units.items()):
        whole = any(name.endswith(".py") and b"attach_stub" in it.read(name) for name in it.names if name.endswith("__init__.py"))
        contents[key] = {name: it.read(name) for name in it.names if _keeps(name, whole)}
        tops[key], infos[key] = it.tops(), it.info
    tops["app"] = {name.partition("/")[0].partition(".")[0] for name in contents["app"] if name.endswith(".py")}

    # What each package means by a name. The first set of packages with a name keeps it plain, and any other gets a name of its own.
    order = ["app"] + sorted(plan.units, key=lambda key: (not plan.units[key].native, key))
    names, called, views, about, mixed = {}, {}, {}, {}, []
    begins = {(top, key) for key in contents for top in tops[key] if top + "/__init__.py" in contents[key] or top + ".py" in contents[key]}
    alone = [key for key in plan.units if plan.units[key].name not in plan.split]
    for key in order:
        seen = plan.seen_from("" if key == "app" else key)
        about[key] = seen
        reached = [key] + [it for it in sorted(seen.values()) if it != key]
        views[key] = {}
        for top in sorted({top for it in reached for top in tops[it]}):
            units = {it for it in reached if top in tops[it]}
            if not any((top, it) in begins for it in units):
                units |= {it for it in alone if top in tops[it] and (top, it) not in begins}  # a folder that packages share, such as `google`
            units = tuple(sorted(units, key=lambda it: ((top, it) not in begins, it)))  # as in a plain site-packages, one that begins it comes first
            real = called.get((top, units))
            if real is None:
                real = top
                if real in names:
                    ending = re.sub(r"\W", "_", "_".join(it.rpartition("-")[2] for it in units if plan.units.get(it) and plan.units[it].name in plan.split) or "own")
                    real = "%s__%s" % (top, ending)
                    while real in names:
                        real += "_"
                names[real], called[top, units] = [top, units], real
            views[key][top] = real
        # Compiled code asks Python for a module by its plain name, so it can't be given another.
        renamed = [top for top, real in views[key].items() if top != real]
        for name in plan.units[key].native if renamed else []:
            mixed += ["compiled code of %s asks for `%s`, and would get the wrong version" % (key, top) for top in renamed if top.encode() in contents[key].get(name, b"")]
    if mixed and not risky:
        raise Trouble("%s\n`--risky` packs it anyway." % "\n".join(sorted(set(mixed))))

    # Each file is kept once. Versions of one package lie side by side in one part, so that what they share is stored once too.
    parts, places = {}, {}
    for key in sorted(contents):
        parts.setdefault(plan.units[key].name if key != "app" else "", []).append(key)
    rows = []
    for _, keys in sorted(parts.items()):
        data = io.BytesIO()
        for name, key in sorted(((name, key) for key in keys for name in contents[key]), key=lambda it: (os.path.splitext(it[0])[1], it)):
            blob = contents[key][name]
            digest = hashlib.sha256(blob).digest()
            if digest not in places:
                places[digest] = [len(rows), data.tell(), len(blob)]
                data.write(blob)
        rows.append(data.getvalue())

    def squeeze(data):
        size = max(1 << 16, min(len(data), 1 << 26))
        return lzma.compress(data, format=lzma.FORMAT_XZ, check=lzma.CHECK_NONE,
                             filters=[{"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME, "dict_size": size}])
    with concurrent.futures.ThreadPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
        packed = list(pool.map(squeeze, rows))
    sums = [hashlib.sha256(it).hexdigest() for it in packed]

    units = {}
    for key, files in contents.items():
        info = infos[key]
        extra = [name for name in files if not name.endswith(".py") and not (info and name.startswith(info + "/"))]
        units[key] = {"files": {name: places[hashlib.sha256(blob).digest()] for name, blob in files.items()}, "info": info, "unpack": bool(extra)}
    native = any(it.native for it in plan.units.values())
    tags = [it.tags for it in plan.units.values() if it.tags]
    fit = [plan.python] if tags else ["3.%d" % n for n in range(20, 8, -1) if all(Version("3.%d.99" % n) in it.python for it in plan.units.values())]
    index = {"app": "app", "start": start, "units": units, "views": views, "names": names, "about": about, "groups": sums,
             "python": {"fit": sorted(fit, key=lambda it: (it != plan.python, -int(it[2:]))), "native": native, "platform": sys.platform,
                        "look": ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]}}
    index["id"] = hashlib.sha256(json.dumps(index, sort_keys=True).encode()).hexdigest()[:32]

    fresh = out + ".new"
    with open(fresh, "wb") as file:
        file.write(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(file, "w") as it:
            def add(name, data, how):
                about_it = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))  # the same input gives the same file
                about_it.external_attr = 0o644 << 16
                it.writestr(about_it, data, how, 9 if how == zipfile.ZIP_DEFLATED else None)
            add("__main__.py", __loader__.get_data(os.path.join(HERE, "runtime.py")), zipfile.ZIP_DEFLATED)
            add("index.json", json.dumps(index, separators=(",", ":"), sort_keys=True), zipfile.ZIP_DEFLATED)
            for n, data in enumerate(packed):
                add("g/%d" % n, data, zipfile.ZIP_STORED)
    os.chmod(fresh, 0o755)
    os.replace(fresh, out)
    raw = sum(len(blob) for files in contents.values() for blob in files.values())
    return raw, os.path.getsize(out)


def main(arguments=None):
    reader = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    reader.add_argument("what", choices=["plan", "pack"])
    reader.add_argument("needs", nargs="*")
    reader.add_argument("--from", dest="folders", action="append", default=[], metavar="FOLDER")
    reader.add_argument("--python", default="%d.%d" % sys.version_info[:2], help="the version that will run it")
    reader.add_argument("--start", metavar="MODULE[:FUNCTION]")
    reader.add_argument("--app", metavar="FOLDER", help="the program's own code")
    reader.add_argument("--risky", action="store_true", help="split a compiled package even if its parts may mix")
    reader.add_argument("-o", dest="out")
    it = reader.parse_args(arguments)
    try:
        plan = Plan(it.needs, it.folders, it.python)
        print("\n".join(plan.tell()))
        if it.what == "pack":
            if not it.start or not it.out:
                raise Trouble("`pack` needs --start and -o")
            raw, size = pack(plan, it.start, it.app, it.out, it.risky)
            print("%s: %s bytes, from %s" % (it.out, format(size, ","), format(raw, ",")))
    except (Trouble, versions.BadVersion) as trouble:
        print("error: %s" % trouble, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
