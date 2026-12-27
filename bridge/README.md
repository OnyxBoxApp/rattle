# One small file for Python and Rattle

`python3 build.py -o tool.pyz` makes one file of about 39 KB. It runs on Python 3.9 and newer, and needs nothing else.

- **`pack`** puts a Python program and every package it needs into one small file. If two packages need different versions of a third, each gets its own.
- **`bridge`** makes a Python module from a [Rattle](https://github.com/anthropics/rattle) library.

It downloads nothing. It packs what is already on the machine.

## Pack a program

```sh
python3 tool.pyz plan fastapi 'rich>=13' --from .venv/lib/python3.12/site-packages
python3 tool.pyz pack fastapi 'rich>=13' --from .venv/lib/python3.12/site-packages --app my_program --start main:run -o my_program.pyz
python3 my_program.pyz
```

`plan` only shows the versions. `--from` can be given more than once, and takes a site-packages folder or a folder of wheels. That is how a second version of a package gets in.

**How versions are chosen.** One version is shared wherever some version suits everyone. Only if none does is a package split, and `plan` says which, and for whom.

**What a split means.** Each package sees its own version in imports, `importlib`, package metadata, pickles and worker processes. The two versions are separate modules, so an object made by one isn't an instance of the other's class. If two packages hand each other such objects, they still need one version.

**What is on disk.** Python source is read from the file itself. A package with compiled parts or data is unpacked once, to `~/Library/Caches/fixed-python` or `~/.cache/fixed-python`, or to `FIXED_PYTHON_CACHE`. Compiled code is kept there too, which makes later starts about as fast as a plain install. `PYTHONDONTWRITEBYTECODE` turns that off, and then each start is 2 to 4 times slower.

**Which Python runs it.** A pack with compiled parts needs the Python version that it was made for. Started with another, it looks for the right one and goes on in that.

## Bridge a Rattle library

```sh
python3 tool.pyz bridge examples/zlib/zip/src/lib.rt --crate zip --label //examples/zlib/zip --also examples/zlib/common/src/lib.rt --place bridge/zip -o bridge/zip
```

It writes two small Rattle crates and a Python file.

- **`front`** turns each `requires` into a check that runs, and calls the library only if it holds. The crate is to be proved, so a check that is missing or too weak is a build error.
- **`door`** has only the functions that C can call. It isn't proved, since nothing can be proved about what C passes.
- **The Python file** checks types and ranges, gives Rattle copies of whatever could change during the call, and turns errors into exceptions. A broken `requires` is a `ValueError`.

A function goes through if it is `#[total]`, takes numbers, bools and slices of numbers, and gives a number, a bool, nothing, or an `Option` or `Result` of those. Any other is left out, and the reason is printed.

## Tests

```sh
python3 fixed_python/tests/run.py python3.9 python3.12
python3.12 -m pip install --target RULES packaging==26.2
PYTHONPATH=RULES python3.12 fixed_python/tests/versions_test.py SITE_PACKAGES
python3 bridge/tests/run.py make FOLDER && python3 bridge/tests/run.py test FOLDER
```

On a machine that can't build Rattle, the bridge's tests use a stand-in in C. That tests the Python side, and nothing of Rattle's.

[KNOWN_PROBLEMS.md](KNOWN_PROBLEMS.md) says what doesn't work yet.
