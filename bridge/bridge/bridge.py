#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Makes a Python module from a Rattle library.

  bridge.py LIBRARY/src/lib.rt --crate NAME --label //path/to:NAME [--also FILE..] [--more FILE.py] -o FOLDER

It writes two Rattle crates and a Python file. The first crate, NAME_front, checks each `requires` as the program runs.
It is proved, so it doesn't build if a check is missing or too weak. The second, NAME_door, only has what C can call.
A function that can't be passed on is left out, and the reason is printed.
"""
import argparse
import os
import re
import sys

import contract_check

HERE = os.path.dirname(os.path.abspath(__file__))
UNSIGNED = {"u8": 8, "u16": 16, "u32": 32, "u64": 64, "usize": 64}
SIGNED = {"i8", "i16", "i32", "i64", "isize"}
NUMBERS = set(UNSIGNED) | SIGNED
RESULTS = NUMBERS | {"bool", "f32", "f64", "()"}
SIGNS = {"≤": "<=", "<": "<", "≥": ">=", ">": ">", "≡": "==", "≢": "!="}
_TOKEN = re.compile(r"\s*(?:(\d[\d_]*|0x[0-9a-fA-F_]+)|([^\W\d][\w']*(?:[.-][^\W\d][\w']*)*)|(\S))")


class No(Exception):
    """Why a function isn't passed on."""


class Terms:
    """A `requires`, as a list of comparisons between sums of products."""

    def __init__(self, text):
        self.words, at = [], 0
        text = re.sub(r"--[^\n]*", "", text).rstrip()
        while at < len(text):
            found = _TOKEN.match(text, at)
            self.words.append(found.group().strip())
            at = found.end()
        self.at = 0
        self.all = self.both()
        if self.at != len(self.words):
            raise No("its `requires` isn't a plain comparison")

    def peek(self):
        return self.words[self.at] if self.at < len(self.words) else ""

    def take(self, word):
        if self.peek() != word:
            raise No("its `requires` isn't a plain comparison")
        self.at += 1

    def both(self):
        found = self.comparison()
        while self.peek() == "×":
            self.at += 1
            found += self.comparison()
        return found

    def comparison(self):
        start = self.at
        if self.peek() == "(":
            try:
                self.at += 1
                found = self.both()
                self.take(")")
                return found
            except No:
                self.at = start
        left = self.sum()
        sign = self.peek()
        if sign not in SIGNS:
            raise No("its `requires` isn't a plain comparison")
        self.at += 1
        return [(left, sign, self.sum())]

    def sum(self):
        found = self.product()
        while self.peek() == "+":
            self.at += 1
            found = ("+", found, self.product())
        return found

    def product(self):
        found = self.power()
        while self.peek() == "*":
            self.at += 1
            found = ("*", found, self.power())
        return found

    def power(self):
        found = self.applied()
        if self.peek() == "^":
            self.at += 1
            by = self.applied()
            if found != ("number", 2) or by not in (("name", "usize_bits"),) and by[0] != "number":
                raise No("its `requires` has a power that isn't of 2")
            return ("limit",) if by == ("name", "usize_bits") else ("number", 2 ** by[1])
        return found

    def applied(self):
        found = self.one()
        if found[0] == "name" and (self.peek() == "(" or re.match(r"[^\W]", self.peek())):
            found = ("call", found[1], self.one())
            if self.peek() == "(" or re.match(r"[^\W]", self.peek()):
                raise No("its `requires` has a function of two things")
        return found

    def one(self):
        word = self.peek()
        self.at += 1
        if word == "(":
            found = self.sum()
            self.take(")")
            return found
        if re.match(r"\d", word):
            return ("number", int(word.replace("_", ""), 0))
        if re.match(r"[^\W\d]", word):
            return ("name", word)
        raise No("its `requires` isn't a plain comparison")


class Checks:
    """The Rattle lines that check a function's `requires`."""

    def __init__(self, library, function):
        self.library, self.lines, self.count = library, [], 0
        self.names = {name: (name, "".join(kind)) for name, kind in function.parameters.items()}
        self.need(function, self.names, 0)

    def need(self, function, names, depth):
        if depth > 5:
            raise No("its `requires` goes too deep")
        for clause in function.clauses:
            if clause.kind == "requires":
                if clause.star:
                    raise No("it has a `requires*`, which is about memory")
                for left, sign, right in Terms(self.library.text(clause)).all:
                    self.compare(left, sign, right, names, depth)

    def compare(self, left, sign, right, names, depth):
        if left == ("limit",):
            left, right, sign = right, left, {"≤": "≥", "<": ">", "≥": "≤", ">": "<"}.get(sign, sign)
        if right == ("limit",):
            if sign != "<":
                raise No("its `requires` compares with 2 ^ usize_bits in another way than <")
            self.value(left, names, depth)  # its steps check that nothing goes past the limit
            return
        kinds = [names[it[1].partition(".")[0]][1] for it in (left, right) if it[0] == "name" and it[1].partition(".")[0] in names]
        if any(it in SIGNED for it in kinds):
            # Without a sum there is nothing to go wrong, and both sides have the same type.
            if any(it[0] not in ("name", "number") for it in (left, right)) or len(set(kinds)) > 1:
                raise No("its `requires` counts with signed numbers")
            sides = [names[it[1]][0] if it[0] == "name" and it[1] in names else str(it[1]) for it in (left, right)]
        elif kinds == ["bool"]:
            sides = [names[it[1]][0] if it[1] in names else it[1] for it in (left, right)]
            if not {"true", "false"} & set(sides):
                raise No("its `requires` compares a bool with a number")
        else:
            sides = [self.value(it, names, depth) for it in (left, right)]
        self.lines.append("if !(%s %s %s) {\n        return None;\n    }" % (sides[0], SIGNS[sign], sides[1]))

    def value(self, term, names, depth):
        """A `usize` that is equal to the term. If it wouldn't fit, the check fails."""
        if term[0] == "number":
            if term[1] >= 2 ** 64:
                raise No("its `requires` has a number over 64 bits")
            return str(term[1])
        if term[0] == "name":
            name, _, end = term[1].partition(".")
            if name in names and not end and names[name][1] in UNSIGNED:
                rust, kind = names[name]
                return rust if kind == "usize" else "(%s as usize)" % rust
            raise No("its `requires` is about `%s`" % term[1])
        if term[0] == "call":
            if term[1] == "length":
                if term[2][0] == "name":
                    name, _, end = term[2][1].partition(".")
                    if name in names and end in ("now", "old") and "[" in names[name][1]:
                        return names[name][0] + ".len()"
                raise No("its `requires` is about another length than a parameter's")
            given = self.value(term[2], names, depth)
            helper, parameter = self.library.counts(term[1])
            if not re.match(r"\w+$", given):
                given = self.keep(given)
            self.need(helper, {parameter: (given, "usize")}, depth + 1)
            return self.keep("%s::%s(%s)" % (self.library.crate, helper.name, given))
        if term[0] in "+*":
            left, right = (self.value(it, names, depth) for it in term[1:])
            if left.isdigit():
                left, right = right, left
            if left.isdigit():
                return self.value(("number", int(left) + int(right) if term[0] == "+" else int(left) * int(right)), names, depth)
            name = self.fresh()
            self.lines.append("let Some(%s) = %s.checked_%s(%s) else {\n        return None;\n    };" % (name, left, "add" if term[0] == "+" else "mul", right))
            return name
        raise No("its `requires` has %s in a sum" % term[0])

    def fresh(self):
        self.count += 1
        return "n%d" % self.count

    def keep(self, value):
        name = self.fresh()
        self.lines.append("let %s = %s;" % (name, value))
        return name


class Library:
    def __init__(self, path, crate, also):
        with open(path, encoding="utf-8") as file:
            self.source = file.read()
        self.crate = crate
        self.read = contract_check.Rust(self.source, ())
        self.others = []
        for it in also:
            with open(it, encoding="utf-8") as file:
                self.others.append(file.read())

    def text(self, clause):
        return self.source[clause.raw[0] + 1:clause.raw[1] - 1]

    def counts(self, spec):
        """The library's function that gives what `spec` does, by its own contract."""
        for it in self.read.functions:
            if "pub" in it.words and not it.holder and not it.module and list(map("".join, it.parameters.values())) == ["usize"] and "".join(it.result) == "usize":
                name = next(iter(it.parameters))
                if any(clause.kind == "ensures" and self.text(clause).split() == ["result", "≡", spec, name] for clause in it.clauses):
                    return it, name
        raise No("its `requires` has `%s`, and no function of the library gives that" % spec)

    def ways(self, name):
        """The variants of an enum that hold nothing."""
        if not re.search(r"\bpub\s+(?:enum\s+%s\b|use\s[^;]*\b%s\b)" % (name, name), self.source):
            raise No("the library doesn't export `%s`" % name)
        for source in [self.source] + self.others:
            found = re.search(r"\benum\s+%s\s*\{(.*?)\n\}" % name, source, re.S)
            if found:
                body = re.sub(r"//[^\n]*|#\[[^\]]*\]", "", found.group(1))
                names = [it.strip() for it in body.split(",") if it.strip()]
                if all(re.match(r"\w+$", it) for it in names):
                    return names
                raise No("`%s` holds more than a choice" % name)
        raise No("`%s` is declared in a file that wasn't given (`--also`)" % name)

    def doc(self, function):
        lines = self.source[:self.source.rindex("\n", 0, function.at) + 1].splitlines()
        found = []
        while lines and (lines[-1].startswith("///") or lines[-1].startswith("#[")):
            line = lines.pop()
            if line.startswith("///"):
                found.append(line[3:].strip())
        return found[::-1]


def shape(library, function):
    """How a function goes through the door, or No."""
    if "unsafe" in function.words:
        raise No("it is unsafe")
    if "async" in function.words:
        raise No("it is async")
    if re.match(r"\s*<", library.source[function.at + len(function.name):]):
        raise No("it is generic")
    if not (library.read.crate_marks | set(function.attributes)) & {"total"}:
        raise No("it isn't `#[total]`, so it might panic, and that would end Python")
    if any(it in library.source[function.at:].split("{", 1)[0] for it in ("total_if", "panics_only_if")):
        raise No("it might panic")
    parameters = []
    for name, words in function.parameters.items():
        kind = "".join(words).replace("&mut", "&mut ")
        plain = re.sub(r"^&(mut )?\[(\w+)\]$", r"\2", kind)
        if plain not in NUMBERS | {"f32", "f64"} and kind != "bool":
            raise No("`%s: %s` can't be passed on" % (name, kind))
        parameters.append((name, kind))
    if any(name == "told" or re.match(r"n\d+$", name) for name, _ in parameters):
        raise No("a parameter has a name that the door uses")
    result = "".join(function.result) or "()"
    found = re.match(r"(Option|Result)<(\w+|\(\))(?:,(\w+))?>$", result)
    holder, plain, error = found.groups() if found else (None, result, None)
    if plain not in RESULTS:
        raise No("its result, `%s`, can't be passed on" % result)
    ways = [None] if holder == "Option" else [(error, it) for it in library.ways(error)] if holder else []
    return parameters, holder, plain, ways, Checks(library, function).lines


def make(library, label, more):
    front, door, table, left_out, errors = [], [], [], [], {}
    for function in library.read.functions:
        if "pub" not in function.words or function.holder or function.module:
            continue
        name = function.name
        try:
            parameters, holder, plain, ways, checks = shape(library, function)
        except No as why:
            left_out.append((name, str(why)))
            continue
        row = ", ".join("%s: %s" % it for it in parameters)
        names = ", ".join(it for it, _ in parameters)
        whole = "".join(function.result) or "()"
        whole = re.sub(r"<(\w+|\(\)),(\w+)>", lambda it: "<%s, %s::%s>" % (it.group(1), library.crate, it.group(2)), whole)
        body = "".join("    %s\n" % it for it in checks)
        front.append("pub fn %s(%s) -> Option<%s> {\n%s    Some(%s::%s(%s))\n}\n" % (name, row, whole, body, library.crate, name, names))
        nothing = {"()": "()", "bool": "false", "f32": "0.0", "f64": "0.0"}.get(plain, "0")
        value = "value"
        arms = ["None => (%s, 1)," % nothing]
        if holder == "Option":
            arms += ["Some(None) => (%s, 2)," % nothing, "Some(Some(value)) => (value, 0),"]
        elif holder:
            arms += ["Some(Err(%s::%s::%s)) => (%s, %d)," % (library.crate, error, it, nothing, n + 2) for n, (error, it) in enumerate(ways)]
            arms += ["Some(Ok(value)) => (value, 0),"]
        else:
            arms += ["Some(%s) => (%s, 0)," % (value, value)]
        symbol = "%s_door_%s" % (library.crate, name)
        door.append('#[unsafe(no_mangle)]\npub extern "C" fn %s(%s) -> %s {\n    let (value, way) = match front::%s(%s) {\n%s    };\n    *told = way;\n    value\n}\n' % (
            symbol, ", ".join(filter(None, [row, "told: &mut u32"])), plain, name, names, "".join("        %s\n" % it for it in arms)))
        for way in ways:
            if way:
                errors.setdefault(way[0], [])
                if way[1] not in errors[way[0]]:
                    errors[way[0]].append(way[1])
        limits = " and ".join("`%s`" % " ".join(library.text(it).split()) for it in function.clauses if it.kind == "requires")
        doc = library.doc(function) + [""] + ["%s %s{ %s }" % (it.kind, it.label + " " if it.label else "", " ".join(library.text(it).split())) for it in function.clauses]
        table.append("%s = _door(%r, %r, %r, %r, [%s],\n    %r,\n    %r)\n" % (name, name, symbol, parameters, plain, ", ".join(it[1] if it else "None" for it in ways), limits, "\n".join(doc).strip()))
    crate = library.crate
    top = "// Made by bridge.py from the contracts of `%s`.\n\n" % crate
    files = {
        "front/src/lib.rt": top + "//! `%s`, for callers that can't prove anything. It gives None if a `requires` doesn't hold.\n\n#![total]\n\n" % crate + "\n".join(front),
        "door/src/lib.rt": top + "//! What C can call. `told` gets 0, or 1 if a `requires` didn't hold, or 2 and up for None and each error.\n\nuse %s_front as front;\nuse std::alloc::Heap;\n\n#[global_allocator]\nstatic HEAP: Heap = Heap;\n\n" % crate + "\n".join(door),
        "front/BUILD.bazel": 'load("//bazel:rules.bzl", "rattle_library")\n\nrattle_library(\n    name = "%s_front",\n    deps = [\n        "%s",\n        "//library/std",\n    ],\n)\n' % (crate, label),
        "door/BUILD.bazel": DOOR.replace("CRATE", crate).replace("LABEL", label),
    }
    python = ['"""`%s`, from Rattle. Made by bridge.py."""\n' % crate]
    python.append(__loader__.get_data(os.path.join(HERE, "door.py")).decode())
    python.append('\n\n_FILE = "%s_door.so"\n_WHERE = "%s_SO"\n' % (crate, crate.upper()))
    for error, ways in errors.items():
        python.append("\n\nclass %s(Exception):\n    pass\n" % error + "".join("\n\nclass %s(%s):\n    pass\n" % (it, error) for it in ways))
    python.append("\n\n" + "\n".join(table))
    if more:
        with open(more, encoding="utf-8") as file:
            python.append(file.read())
    files[crate + ".py"] = "".join(python)
    return files, [it.split("(")[0][7:] for it in front], left_out


DOOR = '''load("@rules_cc//cc:cc_binary.bzl", "cc_binary")
load("//bazel:rules.bzl", "rattle_exports", "rattle_join", "rattle_library")

# C calls it, and no proof covers what C passes. So this crate is unproved, and has no code but the doors.
rattle_library(
    name = "CRATE_door",
    cc_deps = [],
    proved = False,
    deps = [
        "LABEL",
        "//library/std",
        "//PLACE/front:CRATE_front",
    ],
)

rattle_exports(
    name = "exports",
    crate = ":CRATE_door",
)

cc_binary(
    name = "image",
    linkopts = [
        "-z",
        "nodelete",
    ],
    linkshared = True,
    tags = ["manual"],
    deps = [":exports"],
)

rattle_join(
    name = "CRATE_door.so",
    crate = ":CRATE_door",
    image = ":image",
)
'''


def main(arguments=None):
    reader = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    reader.add_argument("library")
    reader.add_argument("--crate", required=True)
    reader.add_argument("--label", required=True, help="the library's Bazel label")
    reader.add_argument("--place", default="bridge", help="the folder in the repository that the output will be in")
    reader.add_argument("--also", action="append", default=[], help="another file, which declares an enum that the library exports")
    reader.add_argument("--more", help="Python code to add at the end")
    reader.add_argument("-o", dest="out", required=True)
    it = reader.parse_args(arguments)
    files, passed, left_out = make(Library(it.library, it.crate, it.also), it.label, it.more)
    for name, text in files.items():
        path = os.path.join(it.out, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            file.write(text.replace("PLACE", it.place))
    print("passed on: %s" % (", ".join(passed) or "nothing"))
    for name, why in left_out:
        print("left out: %s, since %s" % (name, why))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
