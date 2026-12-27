"""Programs that real Rust refuses or that are odd: what does Rattle do? python3 attack.py FILES_DIR WORK (from the rattle folder)"""
import sys, pathlib, re, concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent)); d, work = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve(); sys.argv = [sys.argv[0], str(d), str(work)]
from two_shapes import CR, LIB, go
P = []
for f in sorted(d.glob("*.txt")):
    for b in re.split(r"(?m)^//# ", f.read_text())[1:]: n, s = b.split("\n", 1); P.append((n.strip(), s))
def one(p):
    n, s = p; f = work/f"{n}.rs"; f.write_text(s); r = go(["rustc","--edition","2024","--cap-lints","allow","-C","debuginfo=0","-o",str(work/f"{n}.rust"),str(f)])
    rust = "BUILDS: "+"exit %s %r"%go([str(work/f"{n}.rust")],20)[:2] if r[0]==0 else "refuses: "+"; ".join(re.findall(r"(?m)^error.*",r[2])[:3])[:260]
    q = go(["build/rattle","build","--unproved","--crate-name",n,"--output",str(work/f"{n}.exe"),"--library-crates",",".join(CR),*LIB,f"{n}={f},core,std"])
    if q[0]==0: a = go([str(work/f"{n}.exe")],20); rat = f"BUILDS: exit {a[0]} {a[1][:300]!r} {a[2][:200]!r}"
    else: rat = "refuses: "+" ".join((q[1]+q[2]).split())[:420]
    return f"@@ {n}\n   rust   {rust}\n   rattle {rat}"
if __name__ == "__main__":
    print(len(P), "programs"); print("=====ATTACK====="); [print(x) for x in cf.ThreadPoolExecutor(4).map(one, P)]
