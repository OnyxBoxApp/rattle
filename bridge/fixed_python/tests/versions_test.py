# SPDX-License-Identifier: Apache-2.0
"""Compares our version rules with the reference library, `packaging`, on made-up and real requirements.

The reference has to be 26.1 or newer. Older ones break the written standard, which is at
https://packaging.python.org/en/latest/specifications/version-specifiers/ :
  before 23.1, `==1.3.0.*` didn't take 1.3.post0, though 1.3 is 1.3.0 by the standard's zero padding.
  before 26.1, `>1.1a2` refused 1.1.post1 and 1.1+1, and `<0.post1` took no early version of 0. The standard leaves out
  only what belongs to the named version itself, such as 1.1a2.post1.
STANDARD below holds such cases, with the answer that the text gives. They are asked whatever the reference is.
"""
import glob
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import versions as ours
try:
    import packaging
    from packaging import markers, requirements, specifiers, version as theirs
except ImportError:
    from pip._vendor import packaging
    from pip._vendor.packaging import markers, requirements, specifiers, version as theirs

OLDEST = "26.1"
STANDARD = [
    # The standard's own examples.
    ("==1.1", "1.1.post1", False), ("==1.1.post1", "1.1.post1", True), ("==1.1.*", "1.1.post1", True),
    ("==1.1", "1.1a1", False), ("==1.1a1", "1.1a1", True), ("==1.1.*", "1.1a1", True), ("==1.1", "1.1", True),
    ("==1.1.0", "1.1", True), ("==1.1.dev1", "1.1", False), ("==1.1a1", "1.1", False), ("==1.1.post1", "1.1", False),
    ("==1.1.*", "1.1", True), ("!=1.1", "1.1.post1", True), ("!=1.1.post1", "1.1.post1", False), ("!=1.1.*", "1.1.post1", False),
    (">1.7", "1.7.1", True), (">1.7", "1.7.0.post1", False), (">1.7.post2", "1.7.1", True), (">1.7.post2", "1.7.0.post3", True),
    (">1.7.post2", "1.7.0", False), ("~=2.2", "2.3", True), ("~=2.2", "3.0", False), ("~=1.4.5", "1.5", False),
    ("~=2.2.post3", "2.2.post2", False), ("~=1.4.5a4", "1.4.5a3", False), ("~=2.2.0", "2.3", False),
    # Zero padding, which the reference got wrong before 23.1.
    ("==1.3.0.*", "1.3.post0", True), ("!=0.0.*", "0.dev3", False), ("==1.0.0.*", "1.dev0", True), ("!=0.0.0.*", "0rc0+a.1", False),
    ("==1.3.0.*", "1.3.1", False),
    # The edges of > and <, which it got wrong before 26.1.
    (">1b0.dev0", "1.post0+a.1", True), (">3.0.0.0a2", "3.post1", True), (">2.dev3", "2.post1.dev0+2.b", True), (">0a0", "0rc0.post2", True),
    (">1.1.0a2", "1.1+1", True), ("<0.post1", "0.0b0", True), (">1.1a2", "1.1a2.post1", False), (">1.1a2", "1.1a2+1", False),
    (">1.1", "1.1+1", False), ("<1.1", "1.1rc1", False), ("<1.1rc1", "1.1b1", True), ("<0.post1", "0.post1.dev0", False),
]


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
    print("Python", sys.version.split()[0], "| reference: packaging", packaging.__version__, "from", os.path.dirname(packaging.__file__))
    astray = [it for it in STANDARD if (ours.Version(it[1]) in ours.Range(it[0])) != it[2]]
    print(len(STANDARD), "answers from the standard's text,", len(astray), "wrong")
    for text, v, want in astray:
        print("   %s takes %s | ours: %s | the standard: %s" % (text, v, not want, want))
    if theirs.Version(packaging.__version__) < theirs.Version(OLDEST):
        print("This reference is too old to compare with: before %s it breaks the standard. Nothing else was asked." % OLDEST)
        print("Install one:  python3 -m pip install --target DIR packaging==26.2   then put DIR in PYTHONPATH.")
        return True
    rng = random.Random(7)
    wrong = []
    asked = {"order": 0, "ranges": 0, "requirements": 0, "markers": 0}
    pool = [made_up(rng) + ("+" + rng.choice(["a", "1", "a.1", "2.b"]) if rng.random() < .1 else "") for _ in range(3000)]
    for _ in range(60000):
        a, b = rng.choice(pool), rng.choice(pool)
        x, y, p, q = ours.Version(a), ours.Version(b), theirs.Version(a), theirs.Version(b)
        asked["order"] += 1
        got, want = (x < y, x == y, x.is_early), (p < q, p == q, p.is_prerelease)
        if got != want:
            wrong.append(("order: before, same, early", (a, b), got, want))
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
        want = want.contains(v, prereleases=True)
        if got != want:
            wrong.append(("range", (text, v), got, want))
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
        named = (ours.normal(want.name), sorted(ours.normal(it) for it in want.extras))
        if (got.name, sorted(got.extras)) != named:
            wrong.append(("requirement", text, (got.name, sorted(got.extras)), named))
        for v in rng.sample(pool, 10):
            said = ours.Version(v) in got.range, want.specifier.contains(v, prereleases=True)
            if said[0] != said[1]:
                wrong.append(("requirement's range", (text, v)) + said)
        if want.marker:
            for about in abouts:
                for extra in ("", "test", "dev", "socks"):
                    asked["markers"] += 1
                    said = got.applies(about, [extra] if extra else []), want.marker.evaluate(dict(about, extra=extra))
                    if said[0] != said[1]:
                        wrong.append(("marker", (text, about["python_version"], about["sys_platform"], extra)) + said)
    print("asked:", asked, "wrong:", len(wrong))
    for kind, what, got, want in wrong[:15]:
        print("   %s %s | ours: %s | the reference: %s" % (kind, what, got, want))
    return bool(wrong or astray)


sys.exit(main())
