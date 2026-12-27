"""Compile each program with Rattle and with Rust, run both, and report every split.
python3 two_shapes.py SRC_DIR WORK_DIR   (run from the rattle folder)
A line that a compiler refuses is taken out of both versions, if it is a whole println! statement, and is reported."""
import concurrent.futures as cf, difflib, pathlib, re, subprocess, sys
src, work = (pathlib.Path(a).resolve() for a in sys.argv[1:3]); work.mkdir(parents=True, exist_ok=True)
CR = "core os access heap global alloc std".split()
LIB = [f"{c}=bazel-bin/library/{c}/{c}.rti" for c in CR]
def rattle(n, f, extra=(), out=None):
    return ["build/rattle","build","--unproved","--crate-name",n,"--output",str(out or work/f"{n}.rattle"),*extra,"--library-crates",",".join(CR),*LIB,f"{n}={f},core,std"]
def rust(n, f): return ["rustc","--edition","2024","--cap-lints","allow","-C","debuginfo=0","--crate-name",n,"-o",str(work/f"{n}.rust"),str(f)]
def go(cmd, t=240):
    try: p = subprocess.run(cmd, capture_output=True, timeout=t); return p.returncode, p.stdout.decode("utf8","replace"), p.stderr.decode("utf8","replace")
    except subprocess.TimeoutExpired: return "timeout", "", ""
def balanced(s):
    s = re.sub(r'"(\\.|[^"\\])*"|\'(\\.|[^\'\\])\'', "", s)
    return all(s.count(a)==s.count(b) for a,b in ("()","[]","{}"))
def one(p):
    n = p.stem; lines = re.sub(r";\s*println!\(", ";\nprintln!(", p.read_text()).split("\n"); f = work/f"{n}.rs"; log = []; refused = []
    lines = [q for l in lines for q in (re.split(r"(?<=\{)\s*(?=println!\()", l, maxsplit=1) if l.startswith("fn main") else [l])]
    for attempt in range(25):
        f.write_text("\n".join(lines)); bad = None
        for who, cmd in (("rattle", rattle(n,f)), ("rust", rust(n,f))):
            r = go(cmd)
            if r[0] != 0: bad = (who, r); break
        if not bad: break
        text = bad[1][1]+bad[1][2]
        hit = sorted({int(m) for m in re.findall(re.escape(n)+r"\.rs:(\d+):\d+", text)})
        cut = [h for h in hit if h<=len(lines) and lines[h-1].startswith("println!(") and lines[h-1].rstrip().endswith(";") and balanced(lines[h-1])]
        first = next((l for l in text.splitlines() if "error" in l or "panicked" in l), text[:200])
        refused.append(f"{bad[0]}: {first[:300]}" + (f"  <- {lines[cut[0]-1][:200]}" if cut else "  <- WHOLE PROGRAM"))
        if not cut: return n, "refused", refused, text[:1500]
        lines[cut[0]-1] = "();"
    else: return n, "refused", refused, "gave up"
    args = [[str(i)] for i in range(46)] if n == "overflow" else [[]]
    o3 = go(rattle(n,f,["-O3"],work/f"{n}.o3"), 400)
    forms = ["rattle"] + (["o3"] if o3[0]==0 else [])
    if o3[0]!=0: log.append("O3 DID NOT BUILD: "+(o3[1]+o3[2])[:400])
    split = False
    for a in args:
        want = go([str(work/f"{n}.rust"),*a],60)
        for form in forms:
            got = go([str(work/f"{n}.{form}"),*a],60)
            die = lambda c: "died" if c in (101,-4,-5,-6) else c
            if (die(got[0]),got[1]) != (die(want[0]),want[1]):
                split = True
                d = [l for l in difflib.unified_diff(want[1].splitlines(),got[1].splitlines(),"rust",form,lineterm="",n=0) if not l.startswith("@@")]
                log.append(f"[{form} {' '.join(a)}] exit rust={want[0]} {form}={got[0]}; {len(d)} diff lines\n"+"\n".join(x[:330] for x in d[:24])+f"\n   rust stderr: {want[2][:160]!r}\n   {form} stderr: {got[2][:160]!r}")
    return n, "SPLIT" if split else "same", refused, "\n".join(log)
if __name__ == "__main__":
    res = []
    with cf.ThreadPoolExecutor(4) as ex:
        for r in ex.map(one, sorted(src.glob("*.rs"))): res.append(r); print(r[0], r[1], len(r[2]), "refused", flush=True) if len(res)%20==0 or r[1]!="same" else 0
    print("\n=====REPORT=====")
    for n,s,ref,log in res:
        if s!="same" or ref or log: print(f"\n### {n}: {s}"); [print("  -", x) for x in ref]; print(log)
    print("\nTOTAL", {k: sum(r[1]==k for r in res) for k in ("same","SPLIT","refused")})
