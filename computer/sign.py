# Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
# Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
"""Signal IDs for this program's own code.

  python3 sign.py                 write SIGNAL.txt: the Signal ID of every file, and one for all of them together
  python3 sign.py check           say whether anything has changed since
  python3 sign.py whose FOLDER    say how much of this code is in another folder, even with the names taken off

A Signal ID is the SHA-256 of the bytes, with QB- in front. Anyone can check one: shasum -a 256 FILE
"""
import hashlib, pathlib, re, sys
H = pathlib.Path(__file__).parent
FILES = sorted(p for g in ("Cargo.toml", "LICENSE", "NOTICE", "THIRD_PARTY.md", "page/fonts/*.txt", "*.py", "*/Cargo.toml", "*/src/*.rs", "page/index.html", "page/os.css", "page/os.js", "runs/*.txt", "tests/*.py") for p in H.glob(g))
sid = lambda b: "QB-" + hashlib.sha256(b).hexdigest()
def listing(): return "".join(f"{sid(p.read_bytes())}  {p.relative_to(H).as_posix()}\n" for p in FILES)
def root(): return sid(listing().encode())
def windows(b):
    """Every five lines in a row, without spaces or comments, so that new names and new layout at the top don't hide the rest."""
    l = [re.sub(r"\s+", "", x) for x in re.sub(r"(?m)//.*$|/\*.*?\*/", "", b.decode(errors="replace")).split("\n")]; l = [x for x in l if len(x) > 3]
    return {hashlib.sha256("\n".join(l[i:i+5]).encode()).digest() for i in range(max(1, len(l) - 4))} if l else set()
def main(a):
    if a[:1] == ["whose"]:
        there = [p for p in pathlib.Path(a[1]).rglob("*") if p.is_file() and p.stat().st_size < 4 << 20]
        ids = {hashlib.sha256(p.read_bytes()).digest() for p in there}; w = set().union(*(windows(p.read_bytes()) for p in there)) if there else set()
        for p in FILES:
            if p.suffix in (".txt", ".md", ""): continue
            b = p.read_bytes(); m = windows(b); n = 100 if hashlib.sha256(b).digest() in ids else round(100 * len(m & w) / max(1, len(m)))
            print(f"{'the same file' if hashlib.sha256(b).digest() in ids else str(n) + '% of its lines' if n else 'not there':>20}  {p.relative_to(H)}")
        return
    t = f"Onyx Rattle, by Onyx Box. https://onyxsafebox.com\nAll of it together: {root()}\n\n{listing()}"
    f = H/"SIGNAL.txt"
    if a[:1] == ["check"]: same = f.exists() and f.read_text() == t; print("nothing has changed" if same else "something has changed since it was signed"); sys.exit(not same)
    f.write_text(t); print(root())
if __name__ == "__main__": main(sys.argv[1:])
