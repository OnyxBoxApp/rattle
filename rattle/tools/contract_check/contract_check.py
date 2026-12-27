#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Warns about Rattle contracts that say less than they appear to.

    python3 contract_check.py PATH [PATH ...]

It reads the clauses of `.rt` files, and the `.antt` files below a folder `specs`. It only reads
text: it needs no compiler, changes nothing and runs nothing that it reads. README.md says what
each check looks for and what none of them can see.

Exit status: 0 if there is nothing to report, 1 if there are warnings, 2 if a file can't be read.
"""

import argparse
import collections
import json
import multiprocessing
import os
import re
import sys

# --------------------------------------------------------------------------- what is reported

CHECKS = {
    "literal-pattern": "A literal with a suffix, a sign or quotes binds a variable in a pattern.",
    "path-pattern": "A Rust path such as `Color::Red` binds a variable in a pattern.",
    "constant-pattern": "A constant's name binds a variable in a pattern.",
    "constructor-pattern": "A name spelled like a constructor binds a variable in a pattern.",
    "parameter-pattern": "A parameter's name binds a new variable in a pattern.",
    "glued-pattern": "An operator with no spaces around it is part of a variable's name.",
    "module-constant": "`types.NAME` in a module is the crate root's constant, not the module's.",
    "renamed-trait": "`T-Name` goes by a trait's own name, not by the one it is imported under.",
    "closure-self": "`Self` in a closure's clause is the closure's own type.",
    "last-value-too-early": "A precondition or an invariant about a reference's last value.",
    "cell-equality": "Any two cells, wakers or C function pointers are equal in a clause.",
    "spec-replaces-mark": "A `spec` replaces the crate's `#![total]` or `#![never_panics]`.",
    "io-without-always": "`ensures io` or `requires io` alone allows any IO in between.",
    "limits-nothing": "An entry of `specs/Allows.antt` for something that the table passes over.",
    "not-a-comment": "A `--` that starts no comment, though it looks like one.",
    "lookalike-letter": "A name holds a letter that looks like a Latin one and isn't.",
}

Warning = collections.namedtuple("Warning", "path line column check message")
Tok = collections.namedtuple("Tok", "kind text at")

# --------------------------------------------------------------------------- AnTT text

# A name is any run of characters but white space and these. So `x∷[]`, `n+1`, `1u8` and
# `Color::Red` are each one name.
_NAME = r"(?:«[^»\n]*»|[^\s(){}⦃⦄.;,@\"«»]+)"
_ENDS = r"(?=[\s(){}⦃⦄.;,@\"«»]|$)"
_ANTT = re.compile(
    r"(?P<space>[ \n]+)"
    r"|(?P<odd>[^\S \n]+)"
    r"|(?P<open>\{-)"
    r"|(?P<text>\"(?:[^\"\\\n]|\\.)*\")"
    r"|(?P<byte>b'(?:[ -&(-\[\]-~]|\\x[0-9a-fA-F]{2}|\\.)'" + _ENDS + ")"
    r"|(?P<name>" + _NAME + r"(?:\." + _NAME + ")*)"
    r"|(?P<field>\." + _NAME + ")"
    r"|(?P<mark>.)",
    re.S,
)
# What may stand right before the `--` of a comment. A tab and a no-break space may not.
_BEFORE_A_COMMENT = frozenset(' \n(){}⦃⦄.;,@"»')


def _skip_nested(text, start, opener, closer):
    depth, at = 1, start + 2
    while depth:
        a, b = text.find(opener, at), text.find(closer, at)
        if b < 0:
            return len(text)
        if 0 <= a < b:
            depth, at = depth + 1, a + 2
        else:
            depth, at = depth - 1, b + 2
    return at


def read_antt(text, start=0, braced=False):
    """The tokens from `start`, and where they end. If `braced`, they are those of one `{ .. }`."""
    toks, depth, at, size = [], 0, start, len(text)
    while at < size:
        if text.startswith("--", at) and (at == 0 or text[at - 1] in _BEFORE_A_COMMENT):
            end = text.find("\n", at)
            at = size if end < 0 else end
            continue
        found = _ANTT.match(text, at)
        kind, word = found.lastgroup, found.group()
        if kind == "open":
            at = _skip_nested(text, at, "{-", "-}")
            continue
        if kind == "name" and word.startswith("«") and word.endswith("»") and "." not in word:
            toks.append(Tok("name", word[1:-1], at))
        elif kind != "space":
            toks.append(Tok(kind, word, at))
        at = found.end()
        if braced and kind == "mark":
            depth += (word == "{") - (word == "}")
            if depth == 0:
                return toks[1:-1], at
    return toks, at


_OPENERS = {"(": ")", "{": "}", "⦃": "⦄", "[": "]"}
_CLOSERS = frozenset(_OPENERS.values())


class Text:
    """One stretch of AnTT text: its tokens, and the partner of each bracket."""

    def __init__(self, toks):
        self.toks = toks
        self.partner = {}
        stack = []
        for i, tok in enumerate(toks):
            if tok.text in _OPENERS:
                stack.append(i)
            elif tok.text in _CLOSERS and stack:
                if _OPENERS[toks[stack[-1]].text] == tok.text:
                    begin = stack.pop()
                    self.partner[begin], self.partner[i] = i, begin

    def next(self, i):
        """The token after the one at `i`, or after the brackets that open there."""
        partner = self.partner.get(i, i)
        return max(partner, i) + 1

    def split(self, lo, hi, marks):
        """The stretches between `marks` that stand in no bracket."""
        parts, start, i = [], lo, lo
        while i < hi:
            if self.toks[i].text in marks:
                parts.append((start, i))
                start = i + 1
            i = self.next(i)
        parts.append((start, hi))
        return parts

    def find(self, lo, hi, marks):
        i = lo
        while i < hi:
            if self.toks[i].text in marks:
                return i
            i = self.next(i)
        return None

    def end_of_term(self, lo):
        """Where a term that reaches as far right as it can ends."""
        i = lo
        while i < len(self.toks):
            if self.toks[i].text in _CLOSERS or self.toks[i].text in (",", ";", "|"):
                return i
            i = self.next(i)
        return len(self.toks)

    def names(self, lo, hi):
        """The names that a stretch uses, with the first part of each dotted one."""
        return {t.text.split(".")[0] for t in self.toks[lo:hi] if t.kind == "name"}


# --------------------------------------------------------------------------- patterns

# A variable that a pattern binds. `where` is "case", "clause", "tuple" or "let", and `scope` is
# the stretch of tokens in which it can be used. `beside` has the constructors that other cases
# match at the same place, which show that the value there is of a data type.
Bound = collections.namedtuple("Bound", "tok where scope beside")

# A place in a pattern: the name or sign there, the way to it from the pattern's top, and whether
# it is applied to anything, so that it can only be a constructor.
Place = collections.namedtuple("Place", "tok way applied")

_WORDS = frozenset("_ | [ ] = : → ↦ λ ? record elim let in do as where".split())


def _is_sign(word):
    """Whether a name is only an operator's symbols, as `∷` is."""
    return word != "[]" and not any(c.isalnum() or c in "_'\"" for c in word)


def _places(text, lo, hi, way=()):
    """Each name in a pattern, and each constructor, with its place."""
    toks = text.toks
    parts = text.split(lo, hi, (",",))
    if len(parts) > 1:
        for k, (a, b) in enumerate(parts):
            yield from _places(text, a, b, way + (("," , k),))
        return
    signs = []
    i = lo
    while i < hi:
        if toks[i].kind == "name" and i not in text.partner and _is_sign(toks[i].text):
            if toks[i].text not in _WORDS:
                signs.append(i)
        i = text.next(i)
    if signs:
        yield Place(toks[signs[0]], way, True)
        for k, (a, b) in enumerate(zip([lo] + [i + 1 for i in signs], signs + [hi])):
            yield from _places(text, a, b, way + ((toks[signs[0]].text, k),))
        return
    atoms, i = [], lo
    while i < hi:
        after = min(_after_atom(text, i), hi)
        atoms.append((i, after))
        i = after
    if not atoms:
        return
    head = toks[atoms[0][0]]
    if len(atoms) == 1 or atoms[0][0] in text.partner:
        for k, (a, b) in enumerate(atoms):
            yield from _atom(text, a, b, way + (("", k),) if k else way)
        return
    if head.text != "record":
        yield Place(head, way, True)
    for k, (a, b) in enumerate(atoms[1:]):
        yield from _atom(text, a, b, way + ((head.text, k),))


def _atom(text, lo, hi, way):
    tok = text.toks[lo]
    if lo not in text.partner:
        if tok.kind in ("name", "byte", "text") and tok.text not in _WORDS:
            yield Place(tok, way, False)
    elif tok.text in "{⦃":
        for a, b in text.split(lo + 1, text.partner[lo], (";",)):
            if b - a > 2 and text.toks[a + 1].text == "=":
                yield from _places(text, a + 2, b, way + ((text.toks[a].text, "="),))
    elif tok.text == "(":
        yield from _places(text, lo + 1, text.partner[lo], way)


def _variables(text, lo, hi):
    """The names in a pattern that stand alone, so are not applied to anything."""
    for place in _places(text, lo, hi):
        if place.tok.kind == "name" and not place.applied:
            yield place.tok


def _bound_together(rows, where):
    """The variables of the cases of one `elim`, or the clauses of one definition."""
    beside = {}
    for places, _ in rows:
        for place in places:
            beside.setdefault(place.way, []).append(place)
    for places, scope in rows:
        for place in places:
            if place.tok.kind == "name" and not place.applied:
                others = [p for p in beside[place.way] if p.tok.at != place.tok.at]
                yield Bound(place.tok, where, scope, others)


def _binders(text, lo, hi):
    """The variables in the tuples that a `λ` or a `let` takes apart."""
    i = lo
    while i < hi:
        after = text.next(i)
        if text.toks[i].text == "(" and i in text.partner:
            colon = text.find(i + 1, after - 1, (":",))
            end = after - 1 if colon is None else colon
            if text.find(i + 1, end, (",",)) is not None:
                yield from _variables(text, i + 1, end)
            elif colon is not None and text.toks[i + 1].text == "(":
                yield from _variables(text, i + 1, end)
        elif text.toks[i].text == "record" and i + 1 < hi:
            yield from _variables(text, i + 1, text.next(i + 1))
            after = text.next(i + 1)
        i = after


def _after_atom(text, i):
    i = text.next(i)
    while i < len(text.toks) and text.toks[i].kind == "field":
        i += 1
    return i


def _cases(text, i):
    """The brackets that hold the cases of the `elim` at `i`."""
    toks, size, i = text.toks, len(text.toks), i + 1
    if i < size and toks[i].text == "[":
        after = text.next(i)
        if not (after < size and toks[after].text in ("as", "[")):
            return i
    if i < size:
        i = _after_atom(text, i)
    if i < size and toks[i].text == "as":
        i += 1
        while i < size and toks[i].text != "[" and toks[i].text not in _CLOSERS:
            i = _after_atom(text, i)
    return i if i < size and toks[i].text == "[" and i in text.partner else None


def bound_in_terms(text):
    """Each variable that a pattern inside a term binds."""
    toks = text.toks
    for i, tok in enumerate(toks):
        if tok.kind != "name":
            continue
        if tok.text == "elim":
            begin = _cases(text, i)
            if begin is None:
                continue
            rows = []
            for lo, hi in text.split(begin + 1, text.partner[begin], ("|",)):
                arrow = text.find(lo, hi, ("↦",))
                if arrow is not None:
                    rows.append((list(_places(text, lo, arrow)), (arrow + 1, hi)))
            yield from _bound_together(rows, "case")
        elif tok.text == "λ":
            dot = next((j for j in _walk(text, i + 1) if toks[j].text == "."), None)
            if dot is not None:
                for var in _binders(text, i + 1, dot):
                    yield Bound(var, "tuple", (dot + 1, text.end_of_term(dot + 1)), ())
        elif tok.text == "let":
            equals = next((j for j in _walk(text, i + 1) if toks[j].text == "="), None)
            if equals is None:
                continue
            scope = (_body_of_let(text, equals + 1), text.end_of_term(equals + 1))
            for var in _binders(text, i + 1, equals):
                yield Bound(var, "tuple", scope, ())
            if toks[i + 1].kind == "name" and toks[i + 1].text not in _WORDS:
                yield Bound(toks[i + 1], "let", scope, ())


def _walk(text, i):
    while i < len(text.toks) and text.toks[i].text not in _CLOSERS:
        yield i
        i = text.next(i)


def _body_of_let(text, i):
    depth = 0
    for j in _walk(text, i):
        word = text.toks[j].text
        if word == "let" or word == "unfold":
            depth += 1
        elif word == "in":
            if depth == 0:
                return j + 1
            depth -= 1
    return i


# --------------------------------------------------------------------------- a file of specs/

_MARKS = frozenset("pub abbrev unfoldable pattern instance axiom private".split())
_NO_CLAUSE = frozenset(
    "from use mod data record infix infixl infixr unfolding unfold ruleset mutual where let in do "
    "elim open deriving instances λ".split()
)


class Spec:
    """What a file of `specs/` declares and imports, and the variables that its clauses bind."""

    def __init__(self, source):
        self.source = source
        toks, _ = read_antt(source)
        self.text = Text(toks)
        self.imported, self.declared, self.constructors = set(), set(), set()
        self.has_glob = False
        self.clauses = []
        self._read(toks)

    def _column(self, at):
        return at - self.source.rfind("\n", 0, at) - 1

    def _items(self, toks):
        """Each line that begins in no bracket, with its column and where what it starts ends."""
        begins, i = [], 0
        while i < len(toks):
            at = toks[i].at
            if not self.source[self.source.rfind("\n", 0, at) + 1 : at].strip():
                begins.append((i, self._column(at)))
            j = self.text.next(i)
            i = j
        ends, stack = {}, []
        for i, column in begins:
            while stack and column <= stack[-1][1]:
                ends[stack.pop()[0]] = i
            stack.append((i, column))
        for i, _ in stack:
            ends[i] = len(toks)
        return [(i, column, ends[i]) for i, column in begins]

    def _read(self, toks):
        text = self.text
        data_ends = 0
        for begin, _, end in self._items(toks):
            first = begin
            marks = set()
            while first < end and toks[first].text in _MARKS:
                marks.add(toks[first].text)
                first += 1
            if first >= end:
                continue
            word = toks[first].text
            if word in ("from", "use"):
                self._import(first, end)
                continue
            if word == "data":
                where = text.find(first, end, ("where",))
                if where is not None:
                    data_ends = end
                    self._constructors(where + 1, end)
                if first + 1 < end:
                    self.declared.add(toks[first + 1].text)
                continue
            if word == "record" and first + 1 < end:
                self.declared.add(toks[first + 1].text)
                continue
            if word in _NO_CLAUSE or begin < data_ends:
                continue
            sign = text.find(first, end, (":", "="))
            if sign is None:
                continue
            if toks[sign].text == ":":
                for tok in toks[first:sign]:
                    if tok.kind == "name":
                        self.declared.add(tok.text)
                        if "pattern" in marks:
                            self.constructors.add(tok.text)
            else:
                self.clauses.append((first, sign, end))

    def _constructors(self, lo, end):
        toks = self.text.toks
        for colon in range(lo, end):
            if toks[colon].text != ":" or self._depth_from(lo, colon):
                continue
            i = colon - 1
            line = self.source.rfind("\n", 0, toks[colon].at)
            while i >= lo and toks[i].kind == "name" and toks[i].at > line:
                self.constructors.add(toks[i].text)
                i -= 1

    def _depth_from(self, lo, at):
        i = lo
        while i < at:
            i = self.text.next(i)
        return i != at

    def _import(self, first, end):
        toks = self.text.toks
        use = next((i for i in range(first, end) if toks[i].text == "use"), None)
        if use is None:
            return
        for lo, hi in self.text.split(use + 1, end, (",",)):
            names = [t.text for t in toks[lo:hi] if t.kind == "name"]
            if names:
                self.imported.add(names[-1].split(".")[-1])
                self.has_glob |= names[-1].split(".")[-1] == "*"
        for i in range(use + 1, end):
            if toks[i].text in _OPENERS and i in self.text.partner:
                for tok in toks[i + 1 : self.text.partner[i]]:
                    self.imported.add(tok.text)

    def bound(self):
        yield from bound_in_terms(self.text)
        toks = self.text.toks
        definitions = collections.OrderedDict()
        for first, equals, end in self.clauses:
            head = toks[first]
            named = head.kind == "name" and head.text in self.declared
            if named and first + 1 == equals:
                continue
            places = []
            if named:
                i, k = first + 1, 0
                while i < equals:
                    after = min(_after_atom(self.text, i), equals)
                    places += _atom(self.text, i, after, (("argument", k),))
                    i, k = after, k + 1
            else:
                places += _places(self.text, first, equals)
            key = (head.text, self._column(head.at)) if named else first
            definitions.setdefault(key, []).append((places, (equals + 1, end)))
        for rows in definitions.values():
            yield from _bound_together(rows, "clause")


# --------------------------------------------------------------------------- a `.rt` file

_RUST = re.compile(
    r"(?P<space>\s+)"
    r"|(?P<line>//[^\n]*)"
    r"|(?P<block>/\*)"
    r"|(?P<text>[bc]?r(?P<h>\#*)\".*?\"(?P=h)|[bc]?\"(?:[^\"\\]|\\.)*\")"
    r"|(?P<char>b?'(?:\\x[0-9a-fA-F]{2}|\\u\{[^}]*\}|\\.|[^\\'\n])')"
    r"|(?P<life>'[^\W\d]\w*)"
    r"|(?P<name>\$?(?:r\#)?[^\W\d]\w*)"
    r"|(?P<number>\d\w*(?:\.\d\w*)?)"
    r"|(?P<mark>->|=>|::|--|.)",
    re.S,
)
_CLAUSE = frozenset(("requires", "ensures"))
# These are names elsewhere, so what stands before one has to be a header.
_CLAUSE_IN_HEADER = frozenset(("always", "canceled", "panics_only_if", "spec", "total_if"))
_KEYWORDS = frozenset(
    "as async await break const continue crate dyn else enum extern fn for if impl in let loop "
    "match mod move mut pub ref return static struct super trait type unsafe use where while "
    "yield".split()
)

# A piece of AnTT text in a `.rt` file. `kind` is the clause's word, "import", "prove", or "ghost"
# for a ghost field or member. `label` is its name, and `raw` has the span of its source.
Clause = collections.namedtuple("Clause", "kind text at label star raw")


def _begins_antt(toks):
    """What the `{` after these tokens opens, if it is AnTT text: its kind, label and star."""

    def back(k):
        return toks[-k] if len(toks) >= k else Tok("", "", 0)

    def is_clause(k):
        tok = back(k)
        if tok.kind != "name":
            return False
        if tok.text in _CLAUSE:
            return True
        before = back(k + 1)
        return tok.text in _CLAUSE_IN_HEADER and (
            isinstance(before, Clause)
            or before.text in (")", ">", "]", "!")
            or before.kind == "life"
            or (before.kind == "name" and before.text not in _KEYWORDS)
        )

    last = back(1)
    if isinstance(last, Clause):
        return None
    if is_clause(1):
        return last.text, "", False
    if last.text == "*" and is_clause(2):
        return back(2).text, "", True
    if last.kind == "name" and is_clause(2):
        return back(2).text, last.text, False
    if last.kind == "name" and back(2).text == "*" and is_clause(3):
        return back(3).text, last.text, True
    if last.text == "ghost":
        return "import", "", False
    if last.kind == "text" and back(2).text == "for":
        return "asm", "", False
    if last.text == "!" and back(2).text == "prove":
        return "prove", "", False
    if last.text in (":", "=") and back(3).text == "ghost":
        return "ghost", back(2).text, False
    if last.text == "=" and isinstance(back(2), Clause) and back(2).kind == "ghost":
        return "ghost", back(2).label, False
    return None


def read_rust(source):
    toks, at, size = [], 0, len(source)
    while at < size:
        found = _RUST.match(source, at)
        kind, word = found.lastgroup, found.group()
        kind = "text" if kind == "h" else kind
        if kind == "block":
            at = _skip_nested(source, at, "/*", "*/")
            continue
        if word == "{":
            opened = _begins_antt(toks)
            if opened:
                inner, end = read_antt(source, at, braced=True)
                toks.append(Clause(opened[0], Text(inner), at, opened[1], opened[2], (at, end)))
                at = end
                continue
        if kind not in ("space", "line"):
            toks.append(Tok(kind, word, at))
        at = found.end()
    return toks


def _word(tok):
    return "" if isinstance(tok, Clause) else tok.text


class Function:
    def __init__(self, name, at, module, holder):
        self.name, self.at, self.module, self.holder = name, at, module, holder
        self.attributes, self.words = [], set()
        self.parameters = {}
        self.result = []
        self.clauses = []
        self.is_closure = False
        self.has_body, self.body = True, None


class Rust:
    """The functions, constants and AnTT text of a `.rt` file."""

    def __init__(self, source, module):
        self.source = source
        self.toks = read_rust(source)
        self.module = module
        self.functions, self.constants = [], []
        self.crate_marks = set()
        self.imported = set()
        self.clauses = [t for t in self.toks if isinstance(t, Clause)]
        self.variants = set()
        self.structs = []
        # What `use a::Shape as Form` calls a trait or a type, with its own name.
        self.aliases = {}
        self.traits = set()
        self._pair()
        self._read()
        for clause in self.clauses:
            if clause.kind == "import":
                self._import(clause.text)

    def _pair(self):
        self.partner, stack = {}, []
        for i, tok in enumerate(self.toks):
            word = _word(tok)
            if word in ("(", "[", "{"):
                stack.append(i)
            elif word in (")", "]", "}") and stack:
                begin = stack.pop()
                self.partner[begin], self.partner[i] = i, begin

    def _next(self, i):
        return max(self.partner.get(i, i), i) + 1

    def _import(self, text):
        toks = text.toks
        use = next((i for i, t in enumerate(toks) if t.text == "use"), None)
        if use is None:
            return
        for lo, hi in text.split(use + 1, len(toks), (",",)):
            names = [t.text for t in toks[lo:hi] if t.kind == "name"]
            if names:
                self.imported.add(names[-1].split(".")[-1])

    def _read(self):
        toks, module, holders = self.toks, list(self.module), []
        ends = {}
        in_header = set()
        top_ends = -1
        for i, tok in enumerate(toks):
            at_top = i == top_ends + 1
            if i in ends:
                kind = ends.pop(i)
                if kind == "mod":
                    module.pop()
                holders.pop()
            word = _word(tok)
            if word == "#" and i + 2 < len(toks) and _word(toks[i + 1]) == "!" and _word(toks[i + 2]) == "[":
                inner = [_word(t) for t in toks[i + 3 : self.partner.get(i + 2, i + 3)]]
                # They stand first in a file. One further down belongs to another text.
                if at_top:
                    self.crate_marks.add("".join(inner))
                    top_ends = self.partner.get(i + 2, i + 3)
                continue
            follows = _word(toks[i + 1]) if i + 1 < len(toks) else ""
            if word == "mod" and i + 2 < len(toks) and _word(toks[i + 2]) == "{" and i + 2 in self.partner:
                module.append(follows)
                holders.append("mod")
                ends[self.partner[i + 2]] = "mod"
            elif word in ("impl", "trait") and self._begins_item(i):
                body = self._body(i + 1)
                if body is not None:
                    holders.append(word if word == "impl" else "trait " + follows)
                    if word == "trait":
                        self.traits.add(follows)
                    ends[self.partner[body]] = word
            elif word == "struct" and self._begins_item(i):
                body = self._body(i + 1)
                if body is not None:
                    self.structs.append(self._fields(body + 1, self.partner[body]))
            elif word == "use" and self._begins_item(i):
                self._aliases(i + 1)
            elif word == "enum" and self._begins_item(i):
                body = self._body(i + 1)
                if body is not None:
                    self._variants(body)
            elif word in ("const", "static") and i + 2 < len(toks) and _word(toks[i + 2]) == ":":
                if self._begins_item(i) and not self._is_parameter(i):
                    # Whether it is in no function, trait or impl, so that a clause can name it.
                    is_free = all(h == "mod" for h in holders)
                    self.constants.append((follows, tuple(module), is_free))
            elif word == "fn" and i + 1 < len(toks) and toks[i + 1].kind == "name":
                function = self._function(i, tuple(module), holders[-1] if holders else "")
                self.functions.append(function)
                in_header.update(id(c) for c in function.clauses)
                if function.body in self.partner:
                    holders.append("fn")
                    ends[self.partner[function.body]] = "fn"
        for i, tok in enumerate(toks):
            if isinstance(tok, Clause) and tok.kind not in ("import", "prove", "ghost"):
                if id(tok) not in in_header:
                    self._closure(i, in_header)

    def _is_parameter(self, i):
        return _word(self.toks[i - 1]) in ("<", ",")

    def _begins_item(self, i):
        if i == 0 or isinstance(self.toks[i - 1], Clause):
            return True
        return _word(self.toks[i - 1]) in (";", "{", "}", "]", "pub", "unsafe", ")", "default", "final")

    def _body(self, i):
        while i < len(self.toks):
            if isinstance(self.toks[i], Clause):
                i += 1
                continue
            if _word(self.toks[i]) == "{":
                return i if i in self.partner else None
            if _word(self.toks[i]) in (";", "}", ")"):
                return None
            i = self._next(i)
        return None

    def _variants(self, body):
        fresh, i = True, body + 1
        while i < self.partner[body]:
            word = _word(self.toks[i])
            if word == "#":
                i = self._next(i + 1)
                continue
            if fresh and self.toks[i].kind == "name":
                self.variants.add(word)
            fresh = word == ","
            i = self._next(i)

    def _aliases(self, i):
        while i < len(self.toks) and _word(self.toks[i]) != ";":
            if _word(self.toks[i]) == "as" and i + 1 < len(self.toks):
                own, other = _word(self.toks[i - 1]), _word(self.toks[i + 1])
                if own != other and other != "_":
                    self.aliases[other] = own
            i += 1

    def _fields(self, lo, hi):
        """A struct's fields with their types, and its invariants."""
        fields, invariants = Function("a struct", 0, (), ""), []
        self._parameters(fields, lo, hi)
        for i in range(lo, hi):
            tok = self.toks[i]
            if isinstance(tok, Clause) and tok.kind == "ghost" and _word(self.toks[i - 1]) == ":":
                if _word(self.toks[i + 1]) != "=":
                    invariants.append(tok)
        return fields.parameters, invariants

    def _function(self, i, module, holder):
        toks = self.toks
        function = Function(_word(toks[i + 1]), toks[i + 1].at, module, holder)
        j = i - 1
        while j >= 0:
            word = _word(toks[j])
            if toks[j].kind == "text" or word in ("pub", "const", "unsafe", "async", "extern", "final", "default", "asm", "pin"):
                function.words.add(word)
                j -= 1
            elif word == ")" and j in self.partner and _word(toks[self.partner[j] - 1]) == "pub":
                j = self.partner[j] - 1
            elif word == "]" and j in self.partner and _word(toks[self.partner[j] - 1]) == "#":
                begin = self.partner[j]
                function.attributes.append("".join(_word(t) for t in toks[begin + 1 : j]))
                j = begin - 2
            else:
                break
        j = i + 2
        if j < len(toks) and _word(toks[j]) == "<":
            j = self._past_angles(j)
        if j >= len(toks) or _word(toks[j]) != "(" or j not in self.partner:
            return function
        self._parameters(function, j + 1, self.partner[j])
        self._header(function, self.partner[j] + 1)
        return function

    def _past_angles(self, j):
        depth = 0
        while j < len(self.toks):
            word = _word(self.toks[j])
            depth += (word == "<") - (word == ">")
            j = self._next(j)
            if depth == 0:
                return j
        return j

    def _parameters(self, function, lo, hi):
        """Each parameter's name and the tokens of its type."""
        start, i, depth = lo, lo, 0
        while i <= hi:
            word = _word(self.toks[i]) if i < hi else ","
            depth += (word == "<") - (word == ">")
            if word == "," and (depth <= 0 or i == hi):
                self._parameter(function, start, i)
                start = i + 1
            i = self._next(i) if i < hi else i + 1

    def _parameter(self, function, lo, hi):
        words = [_word(t) for t in self.toks[lo:hi]]
        while words[:2] == ["#", "["]:
            words = words[words.index("]") + 1 :] if "]" in words else []
        if ":" in words:
            colon = words.index(":")
            name = [w for w in words[:colon] if w not in ("mut", "ref", "pin", "pub")]
            if len(name) == 1:
                function.parameters[name[0]] = words[colon + 1 :]
        elif words and words[-1] == "self":
            function.parameters["self"] = words[:-1] + ["Self"]

    def _header(self, function, i):
        toks, in_result = self.toks, False
        while i < len(toks):
            tok = toks[i]
            if isinstance(tok, Clause):
                function.clauses.append(tok)
                in_result = False
                i += 1
                continue
            word = tok.text
            if word in ("{", ";", "}", ")", "]"):
                function.has_body = word == "{"
                function.body = i if word == "{" else None
                return
            if word == "->":
                in_result = True
            elif word == "where" or word in _CLAUSE or word in _CLAUSE_IN_HEADER:
                in_result = False
            elif in_result:
                function.result.append(word)
            i = self._next(i) if word in ("(", "[") and not in_result else i + 1
            if in_result and word in ("(", "["):
                end = self.partner.get(i - 1, i - 1)
                function.result.extend(_word(t) for t in toks[i : end + 1])
                i = end + 1

    def _closure(self, i, seen):
        """The closure whose header holds the clause at `i`."""
        toks, j = self.toks, i - 1
        while j >= 0:
            word = _word(toks[j])
            if word in (")", "]") and j in self.partner:
                j = self.partner[j] - 1
                continue
            if word in ("{", "}", ";", "(", "["):
                return
            if word == "|":
                break
            j -= 1
        close, j = j, j - 1
        while j >= 0 and _word(toks[j]) != "|":
            if _word(toks[j]) in ("{", "}", ";"):
                return
            j = self.partner[j] - 1 if _word(toks[j]) in (")", "]") and j in self.partner else j - 1
        if j < 0:
            return
        function = Function("a closure", toks[j].at, (), "closure")
        function.is_closure = True
        self._parameters(function, j + 1, close)
        self._header(function, close + 1)
        seen.update(id(c) for c in function.clauses)
        self.functions.append(function)


# --------------------------------------------------------------------------- the checks

_PRELUDE = frozenset("Some None Ok Err Pending Ready true false inl inr refl [] yes no squash₁".split())
_NUMBER = re.compile(r"(?:0x[0-9a-fA-F_]+|0o[0-7_]+|0b[01_]+|\d[\d_]*)$")
_SUFFIX = re.compile(
    r"[-+]?(?:0x[0-9a-fA-F_]+?|0o[0-7_]+|0b[01_]+|\d[\d_]*(?:e\d+)?)"
    r"_?(?:[iu](?:8|16|32|64|128|size)|f32|f64)$"
)
_SIGNED = re.compile(r"[-+](?:0x[0-9a-fA-F_]+|\d[\d_]*)$")
_QUOTED = re.compile(r"b?'(?:\\.*|.)'(?:u8)?$")
_GLUED = re.compile(r"[\w'\])]+(?:∷|\+\+|\+|\*|/|%|\^)[\w'\[(]+.*$|[^\W\d]\w*'*-\d+$")
_CONSTANT = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*$")
_CAPITAL = re.compile(r"[A-Z]\w*[a-z]\w*$")
# AnTT's own constructors, for a file that uses one and doesn't import it.
_ANTT_CONSTRUCTORS = frozenset("zero suc nil none some true false tt".split())
_NOTHING_ELSE = frozenset("zero suc nil true false tt".split())


class Known:
    """What the names of a file can mean."""

    def __init__(self, constructors, constants, elsewhere=frozenset(), in_rust=False, may_miss=False):
        self.constructors, self.constants = constructors, constants
        self.elsewhere, self.in_rust, self.may_miss = elsewhere, in_rust, may_miss


def check_patterns(text, bound, known):
    for var, where, scope, beside in bound:
        name = var.text
        if "." in name or name in known.constructors or _NUMBER.match(name):
            continue
        used = name in text.names(*scope)
        if _SUFFIX.match(name) or _SIGNED.match(name) or _QUOTED.match(name):
            yield var, "literal-pattern", (
                f"`{name}` is one name here, so it binds a variable and matches anything. "
                "Bind a name and compare it with `≡`"
            )
        elif "::" in name.strip(":"):
            yield var, "path-pattern", (
                f"`{name}` is one name here, so it binds a variable and matches anything. "
                f"Write `types.{name.split('::')[-1]}`, or compare with `≡`"
            )
        elif name.startswith("[") and name != "[]" and "◌" not in name:
            yield var, "glued-pattern", (
                f"`{name}` is one name here, so it binds a variable and matches any list. "
                "Put spaces inside the brackets"
            )
        elif _GLUED.match(name) and "◌" not in name:
            yield var, "glued-pattern", (
                f"`{name}` is one name here, so it binds a variable and matches anything. "
                "Put spaces around the operator"
            )
        elif where == "let" and used:
            continue
        elif name in known.constants or (_CONSTANT.match(name) and len(name) > 1 and not used):
            yield var, "constant-pattern", (
                f"`{name}` binds a new variable here and matches anything, even if a constant has "
                f"that name. Compare with `≡ types.{name}`"
            )
        elif not known.may_miss and _may_be_meant(name, used, beside, known):
            yield var, "constructor-pattern", (
                f"no constructor `{name}` is in scope here, so it binds a variable and matches "
                f"anything. Write `types.{name}`, import it, or write `_`"
            )


def _may_be_meant(name, used, beside, known):
    """Whether a constructor may have been meant by a variable that a pattern binds."""
    if known.in_rust:
        return name in known.elsewhere or name in _NOTHING_ELSE or not used and bool(
            _CAPITAL.match(name) or name in _ANTT_CONSTRUCTORS
        )
    if used:
        return False
    # In `specs/` a capital can begin the name of any type or claim, and `none` that of a proof. So
    # another case has to match a constructor at the same place, unless this can be nothing else.
    if name in _NOTHING_ELSE:
        return True
    matched = any(
        p.applied or p.tok.text in known.constructors or "." in p.tok.text or _NUMBER.match(p.tok.text)
        for p in beside
    )
    return matched and bool(_CAPITAL.match(name) or name in _ANTT_CONSTRUCTORS)


def _line_and_column(source, at):
    return source.count("\n", 0, at) + 1, at - source.rfind("\n", 0, at)


# What each of these looks like in a common font. A Greek letter that mathematics uses beside the
# Latin one it resembles, such as `ρ` or `ν`, is left out: who writes `ρ'` means a rho.
_LOOKALIKES = {}
for _latin, _others in {
    "a": "а", "c": "сϲ", "d": "ԁ", "e": "е", "h": "һ", "i": "і", "j": "јϳ", "l": "ӏ", "o": "оοօ",
    "p": "р", "q": "ԛ", "s": "ѕ", "v": "ѵ", "w": "ԝ", "x": "х", "y": "у", "n": "ո", "u": "ս",
    "A": "АΑ", "B": "ВΒ", "C": "СϹ", "E": "ЕΕ", "F": "Ϝ", "G": "Ԍ", "H": "НΗ", "I": "ІΙӀ", "J": "Ј",
    "K": "КΚ", "M": "МΜ", "N": "Ν", "O": "ОΟՕ", "P": "РΡ", "Q": "Ԛ", "S": "ЅՏ", "T": "ТΤ", "W": "Ԝ",
    "X": "ХΧ", "Y": "ҮΥ", "Z": "Ζ",
}.items():
    for _other in _others:
        _LOOKALIKES[_other] = _latin
for _k in range(26):
    _LOOKALIKES[chr(0xFF21 + _k)] = chr(65 + _k)
    _LOOKALIKES[chr(0xFF41 + _k)] = chr(97 + _k)
_ANY_LOOKALIKE = re.compile("[" + "".join(_LOOKALIKES) + "]")


def latin_of(name):
    """The all-Latin name that this one would be read as, if it holds a letter of another alphabet."""
    if name.isascii() or not _ANY_LOOKALIKE.search(name):
        return None
    read = "".join(_LOOKALIKES.get(c, c) for c in name)
    has_latin = any(c.isascii() and c.isalpha() for c in name)
    return read if read.isascii() and (has_latin or len(name) > 1) else None


def check_letters(toks):
    for tok in toks:
        if tok.kind in ("name", "field") and not tok.text.isascii():
            for part in tok.text.strip(".").split("."):
                read = latin_of(part)
                if read:
                    odd = next(c for c in part if c in _LOOKALIKES)
                    yield tok, "lookalike-letter", (
                        f"`{part}` isn't `{read}`: it holds U+{ord(odd):04X}, which only looks like "
                        f"`{_LOOKALIKES[odd]}`"
                    )


def check_comments(source, toks):
    """A `--` right after white space that isn't a space."""
    for tok in toks:
        if tok.kind == "odd" and source.startswith("--", tok.at + len(tok.text)):
            yield Tok("odd", "", tok.at + len(tok.text)), "not-a-comment", (
                f"this `--` starts no comment, since U+{ord(tok.text[-1]):04X} stands before it. "
                "Write a space"
            )


# Types that a clause can't see into, by the last part of their path.
_CELLS = frozenset(
    "Cell RefCell OnceCell Mutex RwLock OnceLock LazyCell LazyLock TakeOnce Weak Waker AtomicBool "
    "AtomicI8 AtomicI16 AtomicI32 AtomicI64 AtomicIsize AtomicPtr AtomicU8 AtomicU16 AtomicU32 "
    "AtomicU64 AtomicUsize".split()
)


def opaque_type(words):
    """The type's name, if a clause sees nothing in a value of it."""
    words = [w for w in words if w not in ("&", "mut", "pin", "const") and not w.startswith("'")]
    if words[:3] == ["extern", '"C"', "fn"] or words[:4] == ["unsafe", "extern", '"C"', "fn"]:
        return 'extern "C" fn'
    head = 0
    while words[head + 1 : head + 2] == ["::"]:
        head += 2
    return words[head] if head < len(words) and words[head] in _CELLS else None


_LOOSER = frozenset("× ⊎ → ↔ ( ) , ; { }".split())


def check_equalities(function, clause):
    toks = clause.text.toks
    for i, tok in enumerate(toks):
        if tok.text != "≡" or not 0 < i < len(toks) - 1:
            continue
        if i > 1 and toks[i - 2].text not in _LOOSER:
            continue
        if i + 2 < len(toks) and toks[i + 2].text not in _LOOSER:
            continue
        types = []
        for side in (toks[i - 1], toks[i + 1]):
            name, _, rest = side.text.partition(".")
            if side.kind != "name" or rest not in ("", "now", "old", "new"):
                break
            words = function.result if name == "result" else function.parameters.get(name, [])
            types.append(opaque_type(words))
        if len(types) == 2 and types[0] and types[0] == types[1]:
            yield tok, "cell-equality", (
                f"any two values of `{types[0]}` are equal in a clause, so this holds of any two"
            )


def _is_reborrow(words):
    """Whether a type is a `&mut` or a `&pin mut`."""
    words = [w for w in words if not w.startswith("'") and w != "pin"]
    return words[:2] == ["&", "mut"]


def check_last_values(types, clause, what):
    """`x.new` of a `&mut`, where only its first value is known."""
    toks = clause.text.toks
    for i, tok in enumerate(toks):
        name, _, rest = tok.text.partition(".")
        if tok.kind == "name" and not rest and i > 0 and toks[i - 1].text == "(":
            if i + 2 < len(toks) and toks[i + 1].text == ")" and toks[i + 2].kind == "field":
                rest = toks[i + 2].text[1:]
        name, rest = name.strip("«»"), rest.split(".")[0].strip("«»")
        if tok.kind == "name" and rest == "new" and _is_reborrow(types.get(name, [])):
            yield tok, "last-value-too-early", (
                f"{what} is about `{name}`'s last value, which nobody can promise yet, so it can "
                f"make the contract empty. Write `{name}.old`"
            )


def check_names(function, file, clause):
    """Names that are read as something else than the header shows."""
    if clause.kind != "spec":
        parameters = set(function.parameters) | ({"result"} if function.result else set())
        for bound in bound_in_terms(clause.text):
            name = bound.tok.text
            if name in parameters and name not in clause.text.names(*bound.scope):
                yield bound.tok, "parameter-pattern", (
                    f"`{name}` binds a new variable here and matches anything. It isn't compared "
                    f"with the `{name}` of the header. Compare with `≡`"
                )
    for tok in clause.text.toks:
        if tok.kind != "name":
            continue
        parts = tok.text.split(".")[0].split("-")
        if function.is_closure and parts[0] == "Self":
            yield tok, "closure-self", (
                "`Self` is the closure's own type here, not the type of the `impl` around it"
            )
        if len(parts) > 1 and parts[1] in file.aliases and parts[1] not in file.traits:
            yield tok, "renamed-trait", (
                f"the trait's own name is `{file.aliases[parts[1]]}`, so this isn't its member, "
                f"though it may be another's. Write `{parts[0]}-{file.aliases[parts[1]]}`"
            )


def _passed_over(function):
    """What an entry of `Allows.antt` doesn't limit.

    That is by the reference's section on a module's limit, and by the compiler's `can_have_one`: an
    entry does limit a function with an IO contract if it has `#[unconfined]`.
    """
    specs = [{t.text for t in c.text.toks} for c in function.clauses if c.kind == "spec"]
    if any("limited_to" in words for words in specs):
        return None  # It states its own limit, so nobody needs the entry.
    if function.name == "main" and not function.module and not function.holder:
        return "`main`"
    if "async" in function.words:
        return "an `async` function"
    if function.holder.startswith("trait") and not function.has_body:
        return "a method with no body"
    if any(c.label == "io" for c in function.clauses) and "unconfined" not in function.attributes:
        return "a function with an IO contract"
    if any("any_effects" in words and not words & {"requires", "ensures"} for words in specs):
        return "a function whose own `spec` allows anything"
    return None


def check_limits(spec, functions):
    """The entries `("path", allowance)` of an `Allows.antt`."""
    paths, bare = collections.defaultdict(list), collections.defaultdict(list)
    for function in functions:
        if function.holder.startswith("trait") and not function.has_body:
            path = "::".join([*function.module, function.holder.split()[1]])
            bare[path].append(function.name)
        if function.holder not in ("impl", "fn") and not function.is_closure:
            holder = function.holder.split()[1:]
            paths["::".join([*function.module, *holder, function.name])].append(function)
    toks = spec.text.toks
    for i in range(1, len(toks) - 2):
        if toks[i].kind == "text" and toks[i - 1].text == "(" and toks[i + 1].text == ",":
            path = toks[i].text[1:-1]
            named = paths.get(path, [])
            why = _passed_over(named[0]) if len(named) == 1 else None
            if why and toks[i + 2].text != "unrestricted":
                yield toks[i], "limits-nothing", (
                    f"`{path}` is {why}, which this table passes over, so the entry limits nothing. "
                    "Give the function a clause of its own, such as `limited_to`"
                )
            elif path in bare and toks[i + 2].text != "unrestricted":
                yield toks[i], "limits-nothing", (
                    f"this entry doesn't limit `{'`, `'.join(bare[path])}`, which `{path}` declares "
                    "with no body"
                )


def _says_which(clause):
    """Whether an `ensures io` says anything of the calls made, or plainly says nothing at all."""
    words = [t.text for t in clause.text.toks]
    return words == ["⊤"] or any(w == "io" or w.startswith("io.new") for w in words)


def _is_weaker(words, mark):
    """Whether a `spec` promises less than `#![total]` or `#![never_panics]` does."""
    if mark == "total":
        return "total" not in words
    if "any_effects" in words:
        return True
    return any(
        w == "panics_only_if" and words[i + 1 : i + 2] != ["⊥"] for i, w in enumerate(words)
    )


def check_function(function, file, crate_marks):
    for clause in function.clauses:
        # An `asm fn` can't have such a clause, so the compiler refuses it.
        if clause.kind == "ensures" and clause.label == "io" and function.name != "main":
            has_always = any(c.kind == "always" for c in function.clauses)
            if "asm" not in function.words and not has_always and not _says_which(clause):
                yield clause, "io-without-always", (
                    f"`{function.name}` has an `ensures io` that doesn't mention `io.new`, and no "
                    "`always io`, so it may make any system calls"
                )
    marks = [m for m in ("total", "never_panics") if m in crate_marks]
    for clause in function.clauses:
        if clause.kind == "spec" and marks and not clause.label:
            words = [t.text for t in clause.text.toks]
            replaces = function.is_closure or words[-3:] == ["requires", "run", "ensures"]
            lost = [m for m in marks if _is_weaker(words, m)]
            if function.name == "main" and not function.is_closure:
                lost = [m for m in lost if m == "total"]  # The compiler refuses the other.
            if replaces and lost and "partial" not in function.attributes:
                yield clause, "spec-replaces-mark", (
                    f"this `spec` replaces the crate's `#![{lost[0]}]`, and says less"
                )
        if clause.kind == "requires":
            yield from check_last_values(function.parameters, clause, "this precondition")
        yield from check_names(function, file, clause)
        yield from check_equalities(function, clause)


# --------------------------------------------------------------------------- crates and files


def crate_of(path):
    """The folder of the crate that a file is in, the file's module, and its kind."""
    parts = path.split(os.sep)
    for i in range(len(parts) - 2, 0, -1):
        if parts[i] == "specs":
            return os.sep.join(parts[:i]), None
        if parts[i] == "src":
            inner = parts[i + 1 :]
            inner[-1] = os.path.splitext(inner[-1])[0]
            if inner[-1] in ("lib", "main", "mod"):
                inner.pop()
            return os.sep.join(parts[:i]), tuple(inner)
    return path, ()


def check_crate(paths):
    """The warnings of one crate's files, and what couldn't be read."""
    warnings, errors, rust, specs = [], [], {}, {}
    for path in paths:
        try:
            with open(path, encoding="utf-8", newline="") as file:
                source = file.read()
        except (OSError, UnicodeDecodeError) as error:
            errors.append((path, str(error)))
            continue
        if path.endswith(".antt"):
            specs[path] = Spec(source)
        else:
            rust[path] = Rust(source, crate_of(path)[1] or ())

    constants, marks, roots = set(), set(), set()
    for file in rust.values():
        constants.update(name for name, _, _ in file.constants)
        if not file.module:
            marks |= file.crate_marks
            roots.update(name for name, module, is_free in file.constants if is_free and not module)
    variants = set().union(*(f.variants for f in rust.values())) if rust else set()
    constants = {c for c in constants if len(c) > 1 and c != "_"} - variants

    for path, file in rust.items():
        found = []
        known = Known(_PRELUDE | file.imported, constants, variants - file.imported, in_rust=True)
        known.constructors -= {n for n in file.imported if n in constants}
        for clause in file.clauses:
            text = clause.text
            found += check_letters(text.toks)
            found += check_comments(file.source, text.toks)
            if clause.kind != "import":
                found += check_patterns(text, bound_in_terms(text), known)
        for function in file.functions:
            found += check_function(function, file, marks)
        for fields, invariants in file.structs:
            for clause in invariants:
                found += check_last_values(fields, clause, "this invariant")
        found += check_module_constants(file, roots)
        for tok in file.toks:
            if _word(tok) == "--":
                found.append((tok, "not-a-comment", "this `--` starts no comment in code. Write `//`"))
        warnings += _located(path, file.source, found)

    for path, spec in specs.items():
        known = Known(
            _PRELUDE_OF_SPECS | spec.imported | spec.constructors, constants, may_miss=spec.has_glob
        )
        known.constructors -= {n for n in spec.imported if n in constants}
        found = list(check_letters(spec.text.toks))
        found += check_comments(spec.source, spec.text.toks)
        found += check_patterns(spec.text, spec.bound(), known)
        if path.endswith(os.path.join("specs", "Allows.antt")):
            found += check_limits(spec, [f for file in rust.values() for f in file.functions])
        warnings += _located(path, spec.source, found)
    return warnings, errors


_PRELUDE_OF_SPECS = frozenset("refl yes no squash₁ []".split())


def check_module_constants(file, roots):
    """`types.NAME` in a module that has its own NAME."""
    own = {(module, name) for name, module, is_free in file.constants if module and is_free}
    for function in file.functions:
        for clause in function.clauses:
            for tok in clause.text.toks:
                name = tok.text.split(".")
                if name[0] == "types" and len(name) > 1 and (function.module, name[1]) in own:
                    if name[1] in roots:
                        path = "-".join(function.module + (name[1],))
                        yield tok, "module-constant", (
                            f"`types.{name[1]}` is the crate root's constant. This module's is "
                            f"`types.{path}`"
                        )


def _located(path, source, found):
    seen = set()
    for tok, check, message in found:
        line, column = _line_and_column(source, tok.at)
        if (line, column, check) not in seen:
            seen.add((line, column, check))
            yield Warning(path, line, column, check, message)


def files_below(paths):
    for path in paths:
        if os.path.isfile(path):
            yield path
            continue
        for folder, folders, names in os.walk(path):
            folders.sort()
            inside = "specs" in folder.split(os.sep)
            for name in sorted(names):
                if name.endswith(".rt") or (inside and name.endswith(".antt")):
                    yield os.path.join(folder, name)


def run(paths, jobs=None):
    crates = collections.OrderedDict()
    for path in files_below(paths):
        crates.setdefault(crate_of(path)[0], []).append(path)
    groups = list(crates.values())
    count = sum(map(len, groups))
    warnings, errors = [], []
    jobs = min(jobs or 4, os.cpu_count() or 1)
    if jobs == 1 or count < 200:
        results = map(check_crate, groups)
        pool = None
    else:
        pool = multiprocessing.Pool(jobs)
        results = pool.imap_unordered(check_crate, sorted(groups, key=len, reverse=True))
    for some, unread in results:
        warnings += some
        errors += unread
    if pool:
        pool.close()
        pool.join()
    return sorted(set(warnings)), sorted(errors), count


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("paths", nargs="*", metavar="PATH")
    parser.add_argument("--json", action="store_true", help="print the warnings as JSON")
    parser.add_argument("--only", action="append", choices=sorted(CHECKS), help="run just this check")
    parser.add_argument("--jobs", type=int, help="how many processes to use (4)")
    parser.add_argument("--list", action="store_true", help="list the checks")
    options = parser.parse_args(arguments)
    if options.list:
        for name, says in CHECKS.items():
            print(f"{name}: {says}")
        return 0
    if not options.paths:
        parser.error("give a file or a folder")
    warnings, errors, count = run(options.paths, options.jobs)
    if options.only:
        warnings = [w for w in warnings if w.check in options.only]
    if options.json:
        print(json.dumps([w._asdict() for w in warnings], ensure_ascii=False, indent=1))
    else:
        for w in warnings:
            print(f"{w.path}:{w.line}:{w.column}: {w.check}: {w.message}")
    for path, error in errors:
        print(f"{path}: can't be read: {error}", file=sys.stderr)
    print(f"{count} files, {len(warnings)} warnings", file=sys.stderr)
    return 2 if errors else 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
