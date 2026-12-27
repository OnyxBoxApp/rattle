# SPDX-License-Identifier: Apache-2.0
"""Packs small made-up packages that can't agree, and runs the result in each Python given.

  python3 tests/run.py [PYTHON..]
"""
import concurrent.futures
import os
import signal
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import fixed_python


def wheel(folder, name, version, needs=(), files=None, more=""):
    info = "%s-%s.dist-info/" % (name.replace("-", "_"), version)
    with zipfile.ZipFile(os.path.join(folder, "%s-%s-py3-none-any.whl" % (name.replace("-", "_"), version)), "w") as it:
        for path, text in (files or {}).items():
            it.writestr(path, text)
        it.writestr(info + "METADATA", "Metadata-Version: 2.1\nName: %s\nVersion: %s\n%s%s\nRequires-Dist: in-the-text\n" % (
            name, version, "".join("Requires-Dist: %s\n" % need for need in needs), more))
        it.writestr(info + "entry_points.txt", "[plugins]\n%s = %s:ask\n" % (name, name.replace("-", "_")))


BASE = {
    "base/__init__.py": "VERSION = {v!r}\nfrom . import inner\nimport base.other\nfrom base.other import where\n",
    "base/inner.py": "from base import VERSION\nclass Thing:\n    def __init__(self, n): self.n = n\n    def __reduce__(self): return (Thing, (self.n,))\n",
    "base/other.py": "import base, sys\nwhere = base.VERSION\nsame = sys.modules[__name__.partition('.')[0]] is base\n",
    "base/fail.py": "def fail():\n    raise ValueError('from ' + {v!r})  # line two\n",
    "base/deep/__init__.py": "",
    "base/deep/leaf.py": "import base.inner as it\nfrom ..inner import Thing\nsame = it.Thing is Thing\n",
    "base/data/note.txt": "note {v}",
}
ASKS = """
import base, importlib, importlib.metadata, importlib.util, importlib.resources, os, pkgutil
import base.deep.leaf as leaf
from base.inner import Thing
def ask():
    late = __import__("base")
    with open(os.path.join(os.path.dirname(base.__file__), "data", "note.txt")) as file:
        note = file.read()
    return [base.VERSION, base.where, base.other.same, leaf.same, late.VERSION, importlib.import_module("base.inner").Thing is Thing,
            importlib.metadata.version("base"), importlib.util.find_spec("base.other").loader.unit, note,
            (importlib.resources.files(base) / "data" / "note.txt").read_text(),
            sorted(it.name.rpartition(".")[2] for it in pkgutil.walk_packages(base.__path__, base.__name__ + "."))]
"""


def packages(folder):
    for v in ("1.0", "2.0", "2.5"):
        wheel(folder, "base", v, files={k: t.replace("{v!r}", repr(v)).replace("{v}", v) for k, t in BASE.items()})
    wheel(folder, "old", "1.0", ["base<2"], {"old/__init__.py": ASKS})
    wheel(folder, "new", "1.0", ["base>=2"], {"new/__init__.py": ASKS})
    wheel(folder, "calm", "1.0", ["base>=1"], {"calm/__init__.py": "import base\ndef ask(): return base.VERSION\n"})
    # Two packages that share the folder `shared`, one of them split.
    for v in ("1", "2"):
        wheel(folder, "shared-a", v, files={"shared/a.py": "V = %r\n" % v})
    wheel(folder, "shared-b", "1", ["shared-a==1"], {"shared/b.py": "import shared.a, shared.b\nfrom shared import a\ndef ask(): return shared.a.V + a.V\n"})
    wheel(folder, "shared-c", "1", ["shared-a==2"], {"shared/c.py": "from shared.a import V\ndef ask(): return V\n"})
    # Two that share the folder `plain`, with no clash, and only one of them knows the other. Then compiled code, which asks for `base` by name.
    wheel(folder, "plain-a", "1", files={"plain/a.py": "V = 1\n"})
    wheel(folder, "plain-b", "1", ["plain-a"], {"plain/b.py": "import plain.a\nwhere = plain.a.__name__\n"})
    for name, need in (("hard-old", "old"), ("hard-new", "new")):
        wheel(folder, name, "1", [need, "base<2" if need == "old" else "base>=2"], {name.replace("-", "_") + ".abi3.so": "PyImport_ImportModule base.inner"})
    wheel(folder, "ring-a", "1", ["ring-b"], {"ring_a.py": "import ring_b\nN = 1\ndef ask(): return ring_b.N\n"})
    wheel(folder, "ring-b", "1", ["ring-a"], {"ring_b.py": "N = 2\nimport ring_a\n"})
    wheel(folder, "choosy", "1", ['base==1.0; extra == "past"', 'base>=2; extra != "past"', "nowhere; python_version < '3'"], {"choosy.py": "import base\nV = base.VERSION\n"})
    wheel(folder, "future", "1", files={"future_.py": ""}, more="Requires-Python: >=3.99\n")
    wheel(folder, "future", "0.9", files={"future_.py": "V = 9"})


MAIN = r'''
import json, os, pickle, sys, traceback, multiprocessing
import plain.a, plain.b, old, new, calm, shared.b, shared.c, ring_a, future_, base
from importlib.metadata import entry_points, version, PackageNotFoundError
def double(thing):
    return type(thing)(thing.n * 2)
def main():
    told = {"old": old.ask(), "new": new.ask(), "calm": calm.ask(), "b": shared.b.ask(), "c": shared.c.ask(), "ring": ring_a.ask()}
    told["one folder"] = [plain.a.__name__, plain.b.where, sys.modules["plain.a"] is plain.a]
    told["apart"] = old.Thing is not new.Thing
    told["program"] = [base.VERSION, version("base")]
    told["pickle"] = [type(pickle.loads(pickle.dumps(it.Thing(3)))) is it.Thing for it in (old, new)]
    context = multiprocessing.get_context("spawn")
    with context.Pool(1) as pool:
        told["child"] = [(it.n, type(it) is kind) for it, kind in zip(pool.map(double, [old.Thing(4), new.Thing(5)]), [old.Thing, new.Thing])]
    try:
        import importlib; importlib.import_module(old.base.__name__ + ".fail").fail()
    except ValueError:
        told["trace"] = "raise ValueError('from ' + '1.0')  # line two" in traceback.format_exc()
    found = entry_points()
    found = found.select(group="plugins") if hasattr(found, "select") else found["plugins"]
    told["plugins"] = sorted({it.name for it in found})
    told["load"] = {it.name: it.load()()[0] for it in found if it.name in ("old", "new")}
    try:
        import pip; told["alone"] = False
    except ImportError:
        told["alone"] = True
    told["args"] = sys.argv[1:]
    print(json.dumps(told))
    return 3
'''


def want(v):
    walk = sorted(["deep", "fail", "inner", "leaf", "other"])
    return [v, v, True, True, v, True, v, "base-" + v, "note " + v, "note " + v, walk]


WANT = {"old": want("1.0"), "new": want("2.5"), "calm": "2.5", "b": "11", "c": "2", "ring": 2, "apart": True, "one folder": ["plain.a", "plain.a", True], "program": ["2.5", "2.5"], "pickle": [True, True],
        "child": [[8, True], [10, True]], "trace": True, "plugins": ["base", "calm", "future", "new", "old", "plain-a", "plain-b", "ring-a", "ring-b", "shared-a", "shared-b", "shared-c"],
        "load": {"old": "1.0", "new": "2.5"}, "alone": True, "args": ["a b", "--c"]}
SMALL = r"""
import multiprocessing, sys, calm
def twice(n):
    return n * 2, calm.ask(), __name__
if __name__ == "__main__":
    print(calm.ask(), __name__, sys.argv[1:])
    for how in ("spawn", "forkserver"):
        with multiprocessing.get_context(how).Pool(1) as pool:
            print(how, pool.map(twice, [4]))
"""
# Asks this process to stop at the worst moment: what it wrote is whole, and doesn't have its own name yet.
STOPPED = r"""
import os, signal, sys
where = sys.argv[1]
real = getattr(os, where)
for name in ("SIGTERM", "SIGHUP"):
    signal.signal(getattr(signal, name), signal.SIG_DFL)  # whoever started this may ignore them
def last_step(a, b):
    if sys.argv[2] == "full":
        raise OSError(28, "the disk is full")
    os.kill(os.getpid(), getattr(signal, sys.argv[2]))
    real(a, b)
setattr(os, where, last_step)
import calm
calm.base.__file__
calm.ask()
"""
NEEDS = ["old", "new", "calm", "shared-b", "shared-c", "ring-a", "future", "base", "plain-b", "plain-a"]


def run(python, path, *arguments, **more):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="", **more)  # else a shell that sets it hides half of what is tested here
    return subprocess.run([python, path] + list(arguments), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env, timeout=20)


def main():
    import json
    pythons = sys.argv[1:] or [sys.executable]
    wrong = []
    asked = [0]

    def check(name, got, expected):
        asked[0] += 1
        if got != expected:
            wrong.append("%s\n    got    %r\n    wanted %r" % (name, got, expected))

    with tempfile.TemporaryDirectory() as folder:
        wheels, app, cache = (os.path.join(folder, it) for it in ("wheels", "app", "cache"))
        for it in (wheels, app, cache):
            os.mkdir(it)
        packages(wheels)
        with open(os.path.join(app, "it.py"), "w") as file:
            file.write(MAIN)
        with open(os.path.join(app, "small.py"), "w") as file:
            file.write(SMALL)

        def plan(*needs, **more):
            return fixed_python.Plan(needs, [wheels], more.get("python", "3.12"))

        def trouble(*needs, **more):
            try:
                plan(*needs, **more)
            except fixed_python.Trouble as it:
                return str(it)
            return "no trouble"
        both = plan(*NEEDS)
        check("which packages are split", {k: [str(it.version) for it in v] for k, v in both.split.items()}, {"base": ["1.0", "2.5"], "shared-a": ["1", "2"]})
        check("no split where one version suits everyone", (plan("old", "calm").split, sorted(plan("old", "calm").units)), ({}, ["base-1.0", "calm-1.0", "old-1.0"]))
        check("an extra", [sorted(plan(it).units) for it in ("choosy", "choosy[past]")], [["base-2.5", "choosy-1"], ["base-1.0", "choosy-1"]])
        check("a package that isn't here", trouble("base", "gone>2"), "the program needs `gone>2`. Here: none")
        check("a version that isn't here", trouble("base>7"), "the program needs `base>7`. Here: 1.0, 2.0, 2.5")
        check("a version for another Python", trouble("future>=1"), "the program needs `future>=1`. Here: 0.9, and not for Python 3.12: 1")
        pyz = os.path.join(folder, "it.pyz")

        def packs(*needs):
            try:
                fixed_python.pack(plan(*needs), "it:main", None, pyz)
            except fixed_python.Trouble as it:
                return str(it).split("\n")[0]
            return "it packs"
        check("compiled code with the plain name", packs("hard-old", "new"), "it packs")
        check("compiled code on both sides", packs("hard-old", "hard-new"), "compiled code of hard-old-1 asks for `base`, and would get the wrong version")
        fixed_python.pack(both, "it:main", app, pyz)
        fixed_python.pack(plan(*NEEDS), "it:main", app, pyz + "2")
        with open(pyz, "rb") as a, open(pyz + "2", "rb") as b:
            whole = a.read()
            check("the same input gives the same file", whole == b.read(), True)
        module = os.path.join(folder, "small.pyz")
        fixed_python.pack(plan("calm"), "small", app, module)
        with open(os.path.join(app, "stopped.py"), "w") as file:
            file.write(STOPPED)
        stopped = os.path.join(folder, "stopped.pyz")
        fixed_python.pack(plan("calm"), "stopped", app, stopped)
        check("a program with only source needs no folder", fixed_python.zipfile.ZipFile(module).read("index.json").count(b'"unpack":true'), 1)

        # A byte changed in a part. The parts are stored, so this keeps the zip in order but for its own checksum.
        damaged = os.path.join(folder, "damaged.pyz")
        with zipfile.ZipFile(pyz) as it, zipfile.ZipFile(damaged, "w") as out:
            for name in it.namelist():
                data = it.read(name)
                if name.startswith("g/"):
                    data = data[:len(data) // 2] + bytes([data[len(data) // 2] ^ 1]) + data[len(data) // 2 + 1:]
                out.writestr(name, data)

        def one(python):
            told = run(python, pyz, "a b", "--c", FIXED_PYTHON_CACHE=os.path.join(cache, str(pythons.index(python))))
            try:
                got = json.loads(told.stdout)
            except ValueError:
                got = {"failed": told.stderr[-1500:]}
            if "failed" in got:
                return check(python + ": it ran", got["failed"], "")
            for key in WANT:
                check("%s: %s" % (python, key), got.get(key), WANT[key])
            check(python + ": exit code and errors", (told.returncode, told.stderr), (3, ""))
            told = run(python, module, "x", FIXED_PYTHON_CACHE=cache)
            check(python + ": a module as the program", (told.stdout, told.stderr), ("2.5 __main__ ['x']\n" + "".join("%s [(8, '2.5', '__mp_main__')]\n" % how for how in ("spawn", "forkserver")), ""))
            shut = os.path.join(cache, "shut")
            told = run(python, module, "x", FIXED_PYTHON_CACHE=os.path.join(shut, "in"), TMPDIR=cache)
            check(python + ": no place to write", (told.stdout[:21], told.stderr), ("2.5 __main__ ['x']\nsp", ""))
            for where in ("rename", "replace"):
                for how in ("SIGTERM", "SIGHUP", "full", "SIGKILL"):
                    home = os.path.join(cache, "stopped", str(pythons.index(python)), where + how)
                    told = run(python, stopped, where, how, FIXED_PYTHON_CACHE=home)
                    left = sorted(it.partition("-")[0] if it.startswith(".new-") else it.partition(".")[2] or it for it in os.listdir(os.path.join(home, os.listdir(home)[0])))
                    # Killed outright, nothing can clean up after itself. The next one does, a day later.
                    kept = {"rename": ["5"], "replace": ["5", "code"]}[where] if how in ("SIGTERM", "SIGHUP") else {"rename": ["code"] * (how == "full"), "replace": ["5"]}[where]
                    check("%s: stopped by %s at %s" % (python, how, where), (told.returncode, left), (
                        -getattr(signal, how) if how != "full" else {"rename": 1, "replace": 0}[where], sorted(kept + [".new"] * (how == "SIGKILL"))))
                    if how == "SIGKILL":
                        folder_of = os.path.join(home, os.listdir(home)[0])
                        old, = [os.path.join(folder_of, it) for it in os.listdir(folder_of) if it.startswith(".new-")]
                        os.mkdir(os.path.join(folder_of, ".new-now"))
                        os.utime(old, (time.time() - 90000,) * 2)
                        run(python, stopped, "link", "none", FIXED_PYTHON_CACHE=home)
                        check("%s: swept later, after %s" % (python, where), [it for it in os.listdir(folder_of) if it.startswith(".new-")], [".new-now"])
                        os.rmdir(os.path.join(folder_of, ".new-now"))
            told = run(python, damaged, FIXED_PYTHON_CACHE=os.path.join(cache, "damaged"))
            check(python + ": a damaged file", (told.returncode, "is damaged" in told.stderr), (1, True))
        os.mkdir(os.path.join(cache, "shut"), 0o500)
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(pool.map(one, pythons))
        check("nothing temporary stays", [it for root, folders, files in os.walk(cache) for it in folders + files if it.startswith((".new-", "fixed-python-"))], [])
    print("%d checks in %d Pythons, %d wrong" % (asked[0], len(pythons), len(wrong)))
    for it in wrong:
        print("  " + it)
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
