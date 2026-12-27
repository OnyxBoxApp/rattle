# Copyright 2026 Onyx Box
# SPDX-License-Identifier: Apache-2.0
"""Give Rattle the Rust project's own `tests/ui`: python3 traps.py TESTS_UI WORK PART PARTS   (run from the rattle folder)
A program that rustc refuses should be refused. One that runs with rustc and passes should pass."""
import collections, concurrent.futures as cf, json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent)); ui, work, part, parts = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve(), int(sys.argv[3]), int(sys.argv[4])
sys.argv = [sys.argv[0], str(ui), str(work)]
from two_shapes import CR, LIB, go
SKIP = re.compile(r"#!\[(feature|no_std|no_core|no_main|cfg_attr)|//@ *(\[.*\])? *(aux-|proc-macro|revisions|known-bug|compile-flags|rustc-env|needs-|only-|ignore-(?!wasm|emscripten|cross|remote|sgx|fuchsia|android|vxworks|backends|parallel|pass|i686|windows|msvc|nvptx|test|32bit|arm|musl)|incremental|build-fail)|extern crate|proc_macro|asm!|include(_str|_bytes)?!|^\s*mod \w+;", re.M)
SAFE = {"E0133","E0199","E0200","E0184","E0204","E0277","E0117","E0119","E0120","E0309","E0310","E0373","E0381","E0382","E0384","E0478","E0491","E0492","E0493","E0499","E0502","E0503","E0505","E0506","E0507","E0508","E0509","E0510","E0515","E0521","E0594","E0596","E0597","E0621","E0626","E0700","E0712","E0713","E0716","E0716","E0308","E0004","E0005","E0072","E0391","E0195","E0276","E0053","E0210","E0367","E0366","E0603","E0616","E0451","E0423","E0605","E0606","E0607","E0604","E0512","E0080","life"}
def rustc(f, out, n): return go(["rustc","--edition","2024","--error-format=json","--crate-name",n,"--cap-lints","allow",*out,str(f)], 60)
def fn_of(lines, k):
    k = min(k, len(lines))
    while k > 0 and not re.search(r"\bfn\b", lines[k-1]): k -= 1
    return k
def one(p):
    try: return look(p)
    except Exception as e: return ("MY MISTAKE", p.name, [], repr(e), "")
def look(p):
    t = p.read_text("utf8","replace")
    if SKIP.search(t) or p.stat().st_size > 60000: return None
    n = "t_"+re.sub(r"\W","_",str(p.relative_to(ui))[:-3])[-90:]; f = work/f"{n}.rs"
    t = re.sub(r"^#!\[(allow|deny|warn|forbid|expect)\(.*?\)\]", "", t, flags=re.M)
    if not re.search(r"\bfn\s+main\b", t): t += "\nfn main() {}\n"
    f.write_text(t); L = t.split("\n"); runs = re.search(r"//@ *run-pass", t)
    r = rustc(f, ["-C","debuginfo=0","-o",str(work/f"{n}.rust")] if runs else ["--emit=metadata","-o",str(work/f"{n}.rmeta")], n); (work/f"{n}.rmeta").unlink(missing_ok=True)
    if r[0] == "timeout": return None
    if r[0] == 0 and not runs: return None
    errs = []
    for l in r[2].splitlines():
        try: d = json.loads(l)
        except ValueError: continue
        if d.get("level") != "error" or not d.get("spans"): continue
        code = (d.get("code") or {}).get("code") or ("life" if "lifetime" in d["message"] or "borrow" in d["message"] else "?")
        s = next((s for s in d["spans"] if s["is_primary"]), d["spans"][0]); errs.append((code, s["line_start"], d["message"][:170]))
    if r[0] != 0 and not errs: return None
    exe = work/f"{n}.rattle"
    q = go(["build/rattle","build","--unproved","--crate-name",n,"--output",str(exe),"--library-crates",",".join(CR),*LIB,f"{n}={f},core,std"], 90)
    text = q[1]+q[2]; res = None
    if r[0] == 0:
        if q[0] == 0:
            a, b = go([str(work/f"{n}.rust")], 20), go([str(exe)], 20)
            if a[0] != 0: res = None
            elif (a[0], a[1]) != (b[0], b[1]): res = ("RUNS DIFFERENTLY", n, [], f"rust {a[0]} rattle {b[0]}\n--- rust\n{a[1][:300]}\n--- rattle\n{b[1][:300]}\n{b[2][:500]}", t)
            else: res = ("same", n, [], "", "")
        else: res = ("no build", n, [], next((l for l in text.splitlines() if "error" in l or "panicked" in l), "")[:160], "")
    elif q[0] == 0: res = ("ACCEPTED", n, errs, "", t)
    elif q[0] == "timeout" or q[0] < 0 or "panicked" in text or "internal" in text: res = ("CRASH", n, errs, f"{q[0]} "+text[-500:], t)
    else:
        got = {fn_of(L, int(k)) for k in re.findall(re.escape(n)+r"\.rs:(\d+):", text)}
        miss = [e for e in errs if fn_of(L, e[1]) not in got]; hit = len(miss) < len(errs)
        res = ("PARTLY", n, miss, text[:0], t) if hit and miss else ("refused", n, [], "", "")
    for x in (exe, work/f"{n}.rust"): x.unlink(missing_ok=True)
    return res
if __name__ == "__main__":
    work.mkdir(parents=True, exist_ok=True); files = [p for i, p in enumerate(sorted(p for p in ui.rglob("*.rs") if "auxiliary" not in p.parts)) if i % parts == part]
    print(len(files), "files", flush=True)
    with cf.ThreadPoolExecutor(4) as ex: res = [r for r in ex.map(one, files) if r]
    print("=====TRAPS=====", dict(collections.Counter(r[0] for r in res)))
    (work/"all.json").write_text(json.dumps([r for r in res if r[0] not in ("same","refused")]))
    for kind in ("MY MISTAKE","RUNS DIFFERENTLY","ACCEPTED","PARTLY","CRASH"):
        for k, n, errs, note, t in res:
            if k == kind: print(f"@@ {kind} {n} " + " | ".join(f"{c}:{l} {m}" for c, l, m in errs[:6]) + (("\n"+note) if note else ""))
