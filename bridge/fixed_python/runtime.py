# SPDX-License-Identifier: Apache-2.0
"""The start of a packed program. Each package in it sees the versions that it asked for, even if two of them need different ones."""
import os
import sys
from importlib.machinery import ExtensionFileLoader, ModuleSpec, PathFinder


def _wrong_python(index):
    """Starts again in a Python that fits, if this one doesn't."""
    want = index["python"]
    here = "%d.%d" % sys.version_info[:2]

    def fits(name):
        return name in want["fit"]
    if fits(here) and (not want["native"] or sys.platform == want["platform"]):
        return
    import shutil
    if want["native"] and sys.platform != want["platform"]:
        sys.exit("This program has parts built for %s, and this is %s." % (want["platform"], sys.platform))
    if not os.environ.get("FIXED_PYTHON_AGAIN"):
        for name in want["fit"]:
            for place in [None] + want["look"]:
                found = shutil.which("python" + name, path=place)
                if found:
                    os.environ["FIXED_PYTHON_AGAIN"] = "1"
                    os.execv(found, [found] + sys.argv)
    sys.exit("This program needs Python %s, and this is %s. No other was found." % (" or ".join(want["fit"]), here))


class Held:
    """Puts off a request to stop until what is being written has its own name.

    A pool tells a worker to finish, and then asks it to stop as well. That can come while the worker is leaving, and still writing.
    """
    def __enter__(self):
        import _signal
        self.asked, self.held = [], []
        for name in ("SIGTERM", "SIGHUP"):
            number = getattr(_signal, name, None)
            try:
                if number is not None and _signal.getsignal(number) == _signal.SIG_DFL:  # a program that has its own answer keeps it
                    _signal.signal(number, lambda number, frame: self.asked.append(number))
                    self.held.append(number)
            except ValueError:
                pass  # only the main thread can

    def __exit__(self, *trouble):
        import _signal
        for number in self.held:
            _signal.signal(number, _signal.SIG_DFL)
        for number in self.asked:
            os.kill(os.getpid(), number)


def sweep(folder):
    """Removes what a process left when it was killed outright or the power went. A day is longer than any write takes."""
    import shutil
    import time
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        try:
            if name.startswith(".new-") and os.stat(path).st_mtime < time.time() - 86400:
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
        except OSError:
            pass  # another process has just removed it


class Pack:
    def __init__(self, path):
        import _imp
        import json
        import threading
        import zipfile
        self.path = path
        self.zip = zipfile.ZipFile(path)
        self.index = json.loads(self.zip.read("index.json"))
        self.units = self.index["units"]
        self.views = self.index["views"]
        self.names = self.index["names"]  # the name in sys.modules -> [its own name, units]
        self.groups, self.homes, self.folders, self.fresh = {}, {}, {}, {}
        self.codes, self.codes_data, self.temporary = None, b"", None
        self.lock = threading.RLock()
        self.suffixes = _imp.extension_suffixes()

    def read(self, unit, name):
        group, at, size = self.units[unit]["files"][name]
        with self.lock:
            data = self.groups.get(group)
            if data is None:
                import hashlib
                import lzma
                packed = self.zip.read("g/%d" % group)
                if hashlib.sha256(packed).hexdigest() != self.index["groups"][group]:
                    raise ImportError("%s is damaged: part %d isn't what was packed" % (self.path, group))
                data = self.groups[group] = lzma.decompress(packed)
        return data[at:at + size]

    def cache(self):
        root = os.environ.get("FIXED_PYTHON_CACHE") or os.path.join(
            os.path.expanduser("~/Library/Caches" if sys.platform == "darwin" else os.environ.get("XDG_CACHE_HOME") or "~/.cache"), "fixed-python")
        return os.path.join(root, self.index["id"])

    def code(self, loader):
        """The compiled code of a file. It is kept for the next start, in one file, unless Python was told not to write any."""
        import marshal
        name = loader.unit + "/" + loader.file
        with self.lock:
            if self.codes is None:
                self.codes = {}
                self.codes_path = os.path.join(self.cache(), "%s-%d.code" % (sys.implementation.cache_tag, sys.flags.optimize))
                self.codes_mark = [self.path, sys.version]
                try:
                    with open(self.codes_path, "rb") as file:
                        mark, places, self.codes_data = marshal.loads(file.read())
                    if mark == self.codes_mark:
                        self.codes = places
                except (OSError, ValueError, EOFError, TypeError):
                    pass
            if name in self.codes:
                at, size = self.codes[name]
                return marshal.loads(memoryview(self.codes_data)[at:at + size])
            code = compile(self.read(loader.unit, loader.file), loader.path, "exec", dont_inherit=True)
            if not self.fresh and not sys.dont_write_bytecode:
                import atexit
                atexit.register(self._keep_codes)
            self.fresh[name] = code
            return code

    def _keep_codes(self):
        import marshal
        import tempfile
        with self.lock:
            every = {name: self.codes_data[at:at + size] for name, (at, size) in self.codes.items()}
            every.update((name, marshal.dumps(code)) for name, code in self.fresh.items())
            places, at = {}, 0
            for name, data in every.items():
                places[name] = (at, len(data))
                at += len(data)
            folder = os.path.dirname(self.codes_path)
            try:
                os.makedirs(folder, mode=0o700, exist_ok=True)
                with Held():
                    number, fresh = tempfile.mkstemp(prefix=".new-", dir=folder)
                    try:
                        with open(number, "wb") as file:
                            file.write(marshal.dumps((self.codes_mark, places, b"".join(every.values()))))
                        os.replace(fresh, self.codes_path)
                    except BaseException:
                        os.remove(fresh)
                        raise
                sweep(folder)
            except OSError:
                pass  # the next start compiles again

    def folder(self, unit):
        """The unit's folder on disk. It is written only for a unit that has more than Python source."""
        with self.lock:
            home = self.homes.get(unit)
            if home:
                return home
            about = self.units[unit]
            if not about["unpack"]:
                home = os.path.join(self.path, unit)
            else:
                home = os.path.join(self.cache(), unit)
                if not os.path.isdir(home):
                    try:
                        self._write(unit, home)
                    except PermissionError:
                        home = self._elsewhere(unit)
                    except OSError as trouble:
                        if trouble.errno != 30:  # a disk that can only be read
                            raise
                        home = self._elsewhere(unit)
            self.homes[unit] = home
            return home

    def _elsewhere(self, unit):
        """A folder that lasts as long as the program, for a machine with no place to keep one."""
        if not self.temporary:
            root = os.environ.get("FIXED_PYTHON_TEMPORARY")
            if not root:
                import atexit
                import shutil
                import tempfile
                root = os.environ["FIXED_PYTHON_TEMPORARY"] = tempfile.mkdtemp(prefix="fixed-python-")  # its child processes use it too
                atexit.register(shutil.rmtree, root, ignore_errors=True)
            self.temporary = os.path.join(root, self.index["id"])
        home = os.path.join(self.temporary, unit)
        if not os.path.isdir(home):
            self._write(unit, home)
        return home

    def _write(self, unit, home):
        import shutil
        import tempfile
        folder = os.path.dirname(home)
        os.makedirs(folder, mode=0o700, exist_ok=True)
        with Held():
            fresh = tempfile.mkdtemp(prefix=".new-", dir=folder)
            try:
                for name in self.units[unit]["files"]:
                    path = os.path.join(fresh, *name.split("/"))
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "wb") as out:
                        out.write(self.read(unit, name))
                try:
                    os.rename(fresh, home)
                except OSError:
                    if not os.path.isdir(home):  # else another process has just made it
                        raise
            finally:
                shutil.rmtree(fresh, ignore_errors=True)
        sweep(folder)

    def has_folder(self, unit, name):
        known = self.folders.get(unit)
        if known is None:
            known = self.folders[unit] = set()
            for path in self.units[unit]["files"]:
                while "/" in path:
                    path = path.rpartition("/")[0]
                    known.add(path)
        return name in known

    def unit_of(self, names):
        loader = getattr(names.get("__spec__"), "loader", None)
        return loader.unit if isinstance(loader, (Loader, NativeLoader)) else None

    def asking(self, depth):
        """The unit whose code called us."""
        frame = sys._getframe(depth)
        while frame:
            unit = self.unit_of(frame.f_globals)
            if unit:
                return unit
            frame = frame.f_back
        return self.index["app"]

    def seen_by(self, unit, name):
        """What `name` is called in sys.modules when `unit` asks for it."""
        top, dot, rest = name.partition(".")
        real = self.views.get(unit, {}).get(top)
        return name if real is None else real + dot + rest


class Loader:
    def __init__(self, pack, unit, name, fullname, is_folder):
        self.pack, self.unit, self.file, self.name, self.is_folder = pack, unit, name, fullname, is_folder

    @property
    def path(self):
        return os.path.join(self.pack.folder(self.unit), *self.file.split("/"))

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        exec(self.get_code(self.name), module.__dict__)

    def get_code(self, fullname):
        return self.pack.code(self)

    def get_source(self, fullname):
        from importlib.util import decode_source
        return decode_source(self.pack.read(self.unit, self.file))

    def is_package(self, fullname):
        return self.is_folder

    def get_filename(self, fullname=None):
        return self.path

    def get_resource_reader(self, fullname):
        if sys.version_info < (3, 10):
            return None
        from importlib.readers import FileReader
        return FileReader(self)

    def get_data(self, path):
        inside = os.path.relpath(path, self.pack.folder(self.unit)).replace(os.sep, "/")
        if inside in self.pack.units[self.unit]["files"]:
            return self.pack.read(self.unit, inside)
        with open(path, "rb") as file:
            return file.read()


class Finder:
    def __init__(self, pack):
        self.pack = pack

    def find_spec(self, fullname, path=None, target=None):
        top, _, rest = fullname.partition(".")
        if fullname == "multiprocessing.spawn":
            return self._spawn(fullname, path)
        known = self.pack.names.get(top)
        if not known or top in self.pack.of_python:
            return None
        own, units = known
        place = "/".join([own] + (rest.split(".") if rest else []))
        folders = []
        for unit in units:
            files = self.pack.units[unit]["files"]
            for file, is_folder in ((place + "/__init__.py", True), (place + ".py", False)):
                if file in files:
                    loader = Loader(self.pack, unit, file, fullname, is_folder)
                    spec = ModuleSpec(fullname, loader, origin=loader.path, is_package=is_folder)
                    spec.has_location = True
                    if is_folder:
                        spec.submodule_search_locations = [os.path.join(self.pack.folder(it), *place.split("/"))
                                                           for it in units if self.pack.has_folder(it, place)]
                    return spec
            for ending in self.pack.suffixes:
                for file, is_folder in ((place + "/__init__" + ending, True), (place + ending, False)):
                    if file in files:
                        full = os.path.join(self.pack.folder(unit), *file.split("/"))
                        loader = NativeLoader(fullname, full)
                        loader.unit = unit
                        spec = ModuleSpec(fullname, loader, origin=full, is_package=is_folder)
                        spec.has_location = True
                        return spec
            if self.pack.has_folder(unit, place):
                folders.append(os.path.join(self.pack.folder(unit), *place.split("/")))
        if folders:
            spec = ModuleSpec(fullname, None, is_package=True)
            spec.submodule_search_locations = folders
            return spec
        return None

    def _spawn(self, fullname, path):
        """Has each new process of multiprocessing begin with this pack."""
        spec = PathFinder.find_spec(fullname, path)
        pack, plain = self.pack, spec.loader.exec_module

        def exec_module(module):
            plain(module)
            prepare = module.get_preparation_data

            def get_preparation_data(name):
                data = prepare(name)
                data.pop("init_main_from_name", None)
                data["init_main_from_path"] = pack.path
                return data
            module.get_preparation_data = get_preparation_data
        spec.loader.exec_module = exec_module
        return spec

    def invalidate_caches(self):
        pass

    def find_distributions(self, context=None):
        from importlib.metadata import Distribution
        import pathlib
        pack, unit = self.pack, self.pack.asking(2)
        wanted = getattr(context, "name", None)

        class Packed(Distribution):
            def __init__(self, unit):
                self.unit = unit

            def read_text(self, filename):
                name = pack.units[self.unit]["info"] + "/" + filename
                if name not in pack.units[self.unit]["files"]:
                    return None
                return pack.read(self.unit, name).decode("utf-8", "replace")

            def locate_file(self, path):
                return pathlib.Path(pack.folder(self.unit)) / path
        import re
        plain = wanted and re.sub(r"[-_.]+", "-", wanted).lower()
        for name, it in pack.index["about"].get(unit, {}).items():
            if plain in (None, name):
                yield Packed(it)


class NativeLoader(ExtensionFileLoader):
    """It only adds `unit`, which says whose code is asking."""
    unit = None


class Lister:
    """Lists the modules in a folder that is only in the pack, for pkgutil."""

    def __init__(self, pack, path):
        inside = os.path.relpath(path, pack.path).replace(os.sep, "/")
        unit, _, place = inside.partition("/")
        if not path.startswith(pack.path + os.sep) or unit not in pack.units:
            raise ImportError(path)
        self.pack, self.unit, self.place = pack, unit, place + "/" if place else ""

    def find_spec(self, fullname, target=None):
        return None

    def iter_modules(self, prefix=""):
        seen = {}
        for name in self.pack.units[self.unit]["files"]:
            if name.startswith(self.place):
                first, _, rest = name[len(self.place):].partition("/")
                if rest == "__init__.py":
                    seen[first] = True
                elif not rest and first.endswith(".py") and first != "__init__.py":
                    seen.setdefault(first[:-3], False)
        return [(prefix + name, is_folder) for name, is_folder in sorted(seen.items())]


def install(path):
    import builtins
    import importlib
    import importlib.util
    import zipfile
    import json
    with zipfile.ZipFile(path) as it:
        _wrong_python(json.loads(it.read("index.json")))
    os.environ.pop("FIXED_PYTHON_AGAIN", None)
    pack = Pack(os.path.realpath(path))

    # Only Python's own modules and this pack count, and not what else is on the machine.
    import sysconfig
    import site
    others = {os.path.realpath(it) for it in [sysconfig.get_path("purelib"), sysconfig.get_path("platlib"), site.getusersitepackages()] + site.getsitepackages()}
    sys.path[:] = [it for it in sys.path if os.path.realpath(it) not in others and os.path.basename(it) not in ("site-packages", "dist-packages")]
    kept = ("BuiltinImporter", "FrozenImporter", "PathFinder")
    sys.meta_path[:] = [it for it in sys.meta_path if getattr(it, "__name__", "") in kept]
    for name in [it for it in sys.modules if it.partition(".")[0] in pack.names]:
        del sys.modules[name]
    if hasattr(sys, "stdlib_module_names"):
        pack.of_python = sys.stdlib_module_names
    else:
        own = [it for it in sys.path if os.path.realpath(it) != pack.path]
        pack.of_python = {it for it in pack.names if it in sys.builtin_module_names or PathFinder.find_spec(it, own)}
    # It comes before PathFinder, which would find the parts of a package that is unpacked, and not know whose they are.
    sys.meta_path.insert(0, Finder(pack))
    sys.path_hooks.append(lambda path: Lister(pack, path))

    plain_import, plain_module, plain_find = builtins.__import__, importlib.import_module, importlib.util.find_spec

    def __import__(name, globals=None, locals=None, fromlist=(), level=0):
        if level == 0 and name.partition(".")[0] not in pack.of_python:
            unit = globals and pack.unit_of(globals) or pack.asking(2)
            name = pack.seen_by(unit, name)
        return plain_import(name, globals, locals, fromlist, level)

    def import_module(name, package=None):
        if not name.startswith(".") and name.partition(".")[0] not in pack.of_python:
            name = pack.seen_by(pack.asking(2), name)
        return plain_module(name, package)

    def find_spec(name, package=None):
        if not name.startswith(".") and name.partition(".")[0] not in pack.of_python:
            name = pack.seen_by(pack.asking(2), name)
        return plain_find(name, package)

    builtins.__import__, importlib.import_module, importlib.util.find_spec = __import__, import_module, find_spec
    return pack


def main():
    is_child = __name__ != "__main__"  # a new process of multiprocessing, which wants what the program defines, and not to run it
    pack = install(os.path.dirname(os.path.abspath(__file__)))
    module, _, function = pack.index["start"].partition(":")
    if not function:
        import runpy
        found = runpy.run_module(pack.seen_by("app", module), run_name=__name__, alter_sys=True)
        if is_child:
            globals().update(found)
    elif not is_child:
        import importlib
        found = importlib.import_module(pack.seen_by("app", module))
        for part in function.split("."):
            found = getattr(found, part)
        sys.exit(found())


if __name__ in ("__main__", "__mp_main__"):
    main()
