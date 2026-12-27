# SPDX-License-Identifier: Apache-2.0
"""Compares our version rules with the reference library that pip carries, on made-up and real requirements."""
import glob
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import versions as ours
from pip._vendor.packaging import markers, requirements, specifiers, version as theirs


def made_up(rng):
    text = ("%d!" % rng.randint(0, 1) if rng.random() < .05 else "") + ".".join(str(rng.choice([0, 0, 1, 2, 3, 10])) for _ in range(rng.randint(1, 4)))
    if rng.random() < .3:
        text += rng.choice(["a", "b", "rc", ".alpha", "-beta_", "c", "pre"]) + rng.choice(["", "0", "1", "2"])
    if rng.random() < .2:
        text += rng.choice([".post", "-", "rev", ".r"]) + rng.choice(["0", "1", "2"])
    if rng.random() < .2:
        text += ".dev" + rng.choice(["", "0", "1", "3"])
    return text


def main():
    rng = random.Random(7)
    wrong = []
    asked = {"order": 0, "ranges": 0, "requirements": 0, "markers": 0}
    pool = [made_up(rng) + ("+" + rng.choice(["a", "1", "a.1", "2.b"]) if rng.random() < .1 else "") for _ in range(3000)]
    for _ in range(60000):
        a, b = rng.choice(pool), rng.choice(pool)
        x, y, p, q = ours.Version(a), ours.Version(b), theirs.Version(a), theirs.Version(b)
        asked["order"] += 1
        if (x < y, x == y, x.is_early) != (p < q, p == q, p.is_prerelease):
            wrong.append(("order", a, b))
    for _ in range(120000):
        parts = []
        for _ in range(rng.randint(1, 2)):
            sign = rng.choice(["==", "!=", "<=", ">=", "<", ">", "~="])
            # The reference reads an odd spelling, such as `~=3.1.r0`, by its text. Only the usual one is asked.
            text = str(theirs.Version(made_up(rng)))
            if sign in ("==", "!=") and rng.random() < .4:
                text = ".".join(str(rng.choice([0, 1, 2, 3])) for _ in range(rng.randint(1, 3))) + ".*"
            parts.append(sign + text)
        text = ",".join(parts)
        try:
            want = specifiers.SpecifierSet(text)
        except specifiers.InvalidSpecifier:
            continue
        v = rng.choice(pool)
        asked["ranges"] += 1
        try:
            got = ours.Version(v) in ours.Range(text)
        except ours.BadVersion:
            got = "refused"
        if got != want.contains(v, prereleases=True):
            wrong.append(("range", text, v, got))
    abouts = [dict(ours.about_this_python(), python_version=p, python_full_version=p + ".3", sys_platform=s, platform_system=t, os_name=o)
              for p in ("3.8", "3.9", "3.12", "3.14") for s, t, o in (("linux", "Linux", "posix"), ("darwin", "Darwin", "posix"), ("win32", "Windows", "nt"))]
    seen = set()
    for root in sys.argv[1:]:
        for path in glob.glob(glob.escape(root) + "/*.dist-info/METADATA"):
            for line in open(path, encoding="utf-8", errors="replace"):
                if line.startswith("Requires-Dist:"):
                    seen.add(line.split(":", 1)[1].strip())
    for text in seen:
        try:
            want = requirements.Requirement(text)
        except requirements.InvalidRequirement:
            continue
        got = ours.Requirement(text)
        asked["requirements"] += 1
        if got.name != ours.normal(want.name) or got.extras != {ours.normal(it) for it in want.extras}:
            wrong.append(("requirement", text))
        for v in rng.sample(pool, 10):
            if (ours.Version(v) in got.range) != want.specifier.contains(v, prereleases=True):
                wrong.append(("requirement's range", text, v))
        if want.marker:
            for about in abouts:
                for extra in ("", "test", "dev", "socks"):
                    asked["markers"] += 1
                    if got.applies(about, [extra] if extra else []) != want.marker.evaluate(dict(about, extra=extra)):
                        wrong.append(("marker", text, about["python_version"], about["sys_platform"], extra))
    print("asked:", asked, "wrong:", len(wrong))
    for it in wrong[:15]:
        print("  ", it)
    return bool(wrong)


sys.exit(main())
