# SPDX-License-Identifier: Apache-2.0
"""Python's own rules for version numbers and requirements (PEP 440 and PEP 508), with nothing to install."""
import os
import platform
import re
import sys

_VERSION = re.compile(
    r"v?(?:(\d+)!)?(\d+(?:\.\d+)*)"
    r"(?:[-_.]?(alpha|a|beta|b|preview|pre|c|rc)[-_.]?(\d*))?"
    r"(?:(?:-(\d+))|(?:[-_.]?(post|rev|r)[-_.]?(\d*)))?"
    r"(?:[-_.]?(dev)[-_.]?(\d*))?"
    r"(?:\+([a-z0-9]+(?:[-_.][a-z0-9]+)*))?", re.I)
_PRE = {"alpha": "a", "beta": "b", "preview": "rc", "pre": "rc", "c": "rc"}
_LOW, _HIGH = (-1,), (1,)


class BadVersion(ValueError):
    pass


class Version:
    def __init__(self, text):
        found = _VERSION.fullmatch(text.strip())
        if not found:
            raise BadVersion(text)
        epoch, release, pre, pre_n, dash, post, post_n, dev, dev_n, local = found.groups()
        self.text = text.strip()
        self.epoch = int(epoch or 0)
        self.release = tuple(int(it) for it in release.split("."))
        self.pre = (_PRE.get(pre.lower(), pre.lower()), int(pre_n or 0)) if pre else None
        self.post = int(dash) if dash else int(post_n or 0) if post else None
        self.dev = int(dev_n or 0) if dev else None
        self.local = tuple((1, int(it), "") if it.isdigit() else (0, 0, it.lower()) for it in re.split("[-_.]", local)) if local else None
        self.public = (self.epoch, _trimmed(self.release), self._pre_key(), -1 if self.post is None else self.post,
                       _HIGH if self.dev is None else (0, self.dev))
        self.key = self.public + ((-1,) if self.local is None else (0, self.local),)

    def _pre_key(self):
        if self.pre:
            return (0,) + self.pre
        return _LOW if self.post is None and self.dev is not None else _HIGH

    @property
    def is_early(self):
        return self.pre is not None or self.dev is not None

    def __eq__(self, other):
        return self.key == other.key

    def __lt__(self, other):
        return self.key < other.key

    def __hash__(self):
        return hash(self.key)

    def __repr__(self):
        return self.text


def _beside(a, b):
    return a.public[:2] == b.public[:2]


def _trimmed(release):
    end = len(release)
    while end > 1 and release[end - 1] == 0:
        end -= 1
    return release[:end]


_CLAUSE = re.compile(r"\s*(===|~=|==|!=|<=|>=|<|>)\s*([^\s,]+)\s*")


class Range:
    """The versions that a requirement takes, such as `>=3,<4`."""

    def __init__(self, text=""):
        self.text = text.strip()
        self.clauses = []
        for part in filter(None, (it.strip() for it in self.text.split(","))):
            found = _CLAUSE.fullmatch(part)
            if not found:
                raise BadVersion(text)
            self.clauses.append(self._read(*found.groups()))
        self.takes_early = any(early for _, early in self.clauses)

    @staticmethod
    def _read(sign, text):
        if sign == "===":
            return (lambda v: v.text.lower() == text.lower()), False
        if text.endswith(".*"):
            if sign not in ("==", "!="):
                raise BadVersion(sign + text)
            start = Version(text[:-2])
            n = len(start.release)

            def within(v):
                if v.epoch != start.epoch or (v.release + (0,) * n)[:n] != start.release:
                    return False
                return True
            return (within if sign == "==" else lambda v: not within(v)), False
        want = Version(text)
        early = want.is_early and sign != "!="
        same = (lambda v: v.key == want.key) if want.local else (lambda v: v.public == want.public)
        if sign == "==":
            return same, early
        if sign == "!=":
            return (lambda v: not same(v)), early
        if sign == ">=":
            return (lambda v: v.public >= want.public), early
        if sign == "<=":
            return (lambda v: v.public <= want.public), early
        if sign == "~=":
            n = len(want.release) - 1
            if n < 1:
                raise BadVersion(sign + text)
            return (lambda v: v.public >= want.public and v.epoch == want.epoch and (v.release + (0,) * n)[:n] == want.release[:n]), early
        if sign == "<":
            # `<3` leaves out 3's own early versions, such as 3rc1.
            return (lambda v: v.public < want.public and (want.is_early or not v.is_early or not _beside(v, want) or want.post not in (None, v.post))), early
        # `>3` leaves out 3.post1 and 3+local.
        return (lambda v: v.public > want.public and (want.post is not None or want.dev is not None or v.post is None
                                                      or not _beside(v, want) or v.pre != want.pre)), early

    def __contains__(self, version):
        return all(test(version) for test, _ in self.clauses)

    def __repr__(self):
        return self.text or "any version"


def normal(name):
    return re.sub(r"[-_.]+", "-", name).lower()


_REQUIREMENT = re.compile(r"\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?:\[([^\]]*)\])?\s*(@[^;]*|[^;]*?)\s*(?:;(.*))?", re.S)


class Requirement:
    def __init__(self, text):
        found = _REQUIREMENT.fullmatch(text)
        if not found:
            raise BadVersion(text)
        self.text = text.strip()
        self.name = normal(found[1])
        self.extras = frozenset(normal(it.strip()) for it in (found[2] or "").split(",") if it.strip())
        range_text = found[3].strip()
        self.range = Range("" if range_text.startswith("@") else range_text.strip("()"))
        self.marker = found[4].strip() if found[4] else None

    def applies(self, about, extras=()):
        if not self.marker:
            return True
        return any(holds(self.marker, dict(about, extra=it)) for it in (list(extras) or [""]))

    def __repr__(self):
        return self.text


_TOKEN = re.compile(r"\s*(\(|\)|'[^']*'|\"[^\"]*\"|===|~=|==|!=|<=|>=|<|>|[A-Za-z_][A-Za-z_.0-9]*)")
_VERSIONS = {"python_version", "python_full_version", "implementation_version"}


def holds(marker, about):
    tokens, at = [], 0
    marker = marker.strip()
    while at < len(marker):
        found = _TOKEN.match(marker, at)
        if not found:
            raise BadVersion(marker)
        tokens.append(found[1])
        at = found.end()
    tokens.append("")
    place = [0]

    def take():
        place[0] += 1
        return tokens[place[0] - 1]

    def either():
        value = both()
        while tokens[place[0]] == "or":
            take()
            value = both() or value
        return value

    def both():
        value = one()
        while tokens[place[0]] == "and":
            take()
            value = one() and value
        return value

    def one():
        if tokens[place[0]] == "(":
            take()
            value = either()
            if take() != ")":
                raise BadVersion(marker)
            return value
        left, sign = take(), take()
        if sign == "not":
            sign += " " + take()
        return compare(left, sign, take())

    def compare(left, sign, right):
        def value(it):
            if it[:1] in ("'", '"'):
                return it[1:-1]
            if it.replace(".", "_") not in about:
                raise BadVersion(marker)
            return about[it.replace(".", "_")]
        a, b = value(left), value(right)
        if "extra" in (left, right):
            a, b = normal(a), normal(b)
        if sign in ("in", "not in"):
            return (a in b) == (sign == "in")
        if left in _VERSIONS or right in _VERSIONS:
            if left not in _VERSIONS:
                a, b, sign = b, a, {"<": ">", ">": "<", "<=": ">=", ">=": "<="}.get(sign, sign)
            return Version(a) in Range(sign + b)
        tests = {"==": a == b, "!=": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b, "===": a == b}
        if sign not in tests:
            raise BadVersion(marker)
        return tests[sign]

    value = either()
    if tokens[place[0]] != "":
        raise BadVersion(marker)
    return value


def about_this_python():
    n = sys.implementation.version
    kind = "" if n.releaselevel == "final" else n.releaselevel[0] + str(n.serial)
    return {
        "python_version": "%d.%d" % sys.version_info[:2], "python_full_version": platform.python_version(),
        "os_name": os.name, "sys_platform": sys.platform, "platform_machine": platform.machine(),
        "platform_system": platform.system(), "platform_release": platform.release(), "platform_version": platform.version(),
        "platform_python_implementation": platform.python_implementation(),
        "implementation_name": sys.implementation.name, "implementation_version": "%d.%d.%d" % n[:3] + kind, "extra": "",
    }
