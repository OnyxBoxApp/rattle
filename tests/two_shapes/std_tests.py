# Copyright 2026 Onyx Box
# SPDX-License-Identifier: Apache-2.0
"""Give Rattle the examples in the documentation of Rust's library, and its unit tests, each as a program of its own.
python3 std_tests.py RUST_LIBRARY WORK PART PARTS   (run from the rattle folder)"""
import collections, concurrent.futures as cf, json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent)); lib, work, part, parts = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve(), int(sys.argv[3]), int(sys.argv[4])
sys.argv = [sys.argv[0], str(lib), str(work)]
from two_shapes import CR, LIB, go
INT = [("int_macros", {"SelfT":"i32","UnsignedT":"u32","ActualT":"i32","BITS":"32","BITS_MINUS_ONE":"31","Min":"-2147483648","Max":"2147483647"}), ("int_macros", {"SelfT":"i128","UnsignedT":"u128","ActualT":"i128","BITS":"128","BITS_MINUS_ONE":"127"}), ("int_macros", {"SelfT":"i8","UnsignedT":"u8","ActualT":"i8","BITS":"8","BITS_MINUS_ONE":"7","Min":"-128","Max":"127"}),
       ("uint_macros", {"SelfT":"u32","SignedT":"i32","ActualT":"u32","BITS":"32","BITS_MINUS_ONE":"31","MAX":"4294967295"}), ("uint_macros", {"SelfT":"u8","SignedT":"i8","ActualT":"u8","BITS":"8","BITS_MINUS_ONE":"7","MAX":"255"}), ("uint_macros", {"SelfT":"u128","SignedT":"i128","ActualT":"u128","BITS":"128","BITS_MINUS_ONE":"127"}), ("uint_macros", {"SelfT":"u64","SignedT":"i64","ActualT":"u64","BITS":"64","BITS_MINUS_ONE":"63","MAX":"18446744073709551615"})]
def pieces(s, env):
    out = ""
    for m in re.finditer(r'"((?:\\.|[^"\\])*)"|stringify!\(\$(\w+)\)|\$(\w+)|(\d+)', s):
        if m[1] is not None: out += re.sub(r"\\(.)", lambda k: {"n":"\n","t":"\t"}.get(k[1],k[1]), m[1])
        elif m[4]: out += m[4]
        else:
            k = m[2] or m[3]
            if k not in env: return None
            out += env[k].strip('"')
    return out
def docs(f, env):
    lines, rows = f.read_text("utf8").split("\n"), []
    text = "\n".join(lines); text = re.sub(r"#\[doc = concat!\(((?:\"(?:\\.|[^\"\\])*\"|[^\"\]])*?)\)\]", lambda m: "/// "+(lambda p: "@@SKIP" if p is None else p)(pieces(m[1], env)).lstrip(" ").join(["",""]) if False else "/// "+((lambda p: "@@SKIP" if p is None else (p[1:] if p.startswith(" ") else p))(pieces(m[1], env))), text)
    for k, l in enumerate(text.split("\n"), 1):
        m = re.match(r"\s*//[/!] ?(.*)$", l); rows.append((k, m[1] if m else None))
    inside, buf, start, tag = False, [], 0, ""
    for k, l in rows:
        if l is None: inside = False; buf = []; continue
        m = re.match(r"\s*```(.*)$", l)
        if m and not inside: inside, buf, start, tag = True, [], k, m[1].strip()
        elif m:
            inside = False; tags = set(re.split(r"[,\s]+", tag)) - {""}
            if tags <= {"rust","edition2021","edition2024","should_panic"} and "should_panic" not in tags and not any("@@SKIP" in x for x in buf): yield start, "\n".join(re.sub(r"^(\s*)# ?(?!\[|!)", r"\1", x) if re.match(r"\s*#( |$)", x) else x.replace("##","#",1) if x.lstrip().startswith("##") else x for x in buf)
        elif inside: buf.append(l)
def items(t):
    """The top-level items of a file, by their brackets."""
    out, cur, depth = [], "", 0; toks = re.finditer(r'//[^\n]*|/\*.*?\*/|r(#*)".*?"\1|b?"(?:\\.|[^"\\])*"|b?\'(?:\\.[^\']*|[^\'\\])\'|.', t, re.S)
    for m in toks:
        s = m[0]
        if s.startswith("//") or s.startswith("/*"): continue
        cur += s
        if s in "([{": depth += 1
        elif s in ")]}":
            depth -= 1
            if depth == 0 and s == "}" and not re.match(r"\s*(#\[[^\n]*\]\s*)*(pub\S* )?(use|const|static)\b", cur): out.append(cur.strip()); cur = ""
        elif s == ";" and depth == 0: out.append(cur.strip()); cur = ""
    return [x for x in out if x not in ("",";")]
def jobs():
    for d in ("core","alloc","std"):
        for f in sorted((lib/d/"src").rglob("*.rs")):
            if re.search(r"/(sys|os|unstable|simd|intrinsics|arch|portable)/|stdarch", str(f)): continue
            name = "d_"+d+"_"+re.sub(r"\W","_",str(f.relative_to(lib/d/"src"))[:-3])
            envs = [e for n, e in INT if f.stem == n] or [{}]
            for j, env in enumerate(envs):
                for k, code in docs(f, env): yield f"{name}_{k}_{j}", code, ""
    for d in ("coretests","alloctests"):
        for f in sorted((lib/d/"tests").rglob("*.rs")):
            if f.stat().st_size > 400000: continue
            try: its = items(f.read_text("utf8"))
            except Exception: continue
            tests = [(re.search(r"\bfn (\w+)\s*\(\s*\)", x), x) for x in its if re.search(r"#\[test\]", x) and "should_panic" not in x and "#[ignore" not in x]
            rest = [x for x in its if "#[test]" not in x and "#[bench]" not in x and not x.startswith("#![")]; uses = [x for x in rest if re.match(r"(#\[.*\]\s*)*use ", x) and "crate::" not in x and "super::" not in x and "test::" not in x]
            fix = lambda s: re.sub(r"\balloc::(?!Layout|alloc|Global)", "std::", s)
            for m, x in tests:
                if not m: continue
                x = re.sub(r"#\[(test|cfg|cfg_attr)\b[^\n]*\]", "", x); call = f"\nfn main() {{ let _ = {m[1]}(); }}\n"
                yield "u_"+d+"_"+re.sub(r"\W","_",str(f.relative_to(lib/d/"tests"))[:-3])+"_"+m[1], fix("\n".join(uses)+"\n"+x+call), fix("\n".join(r for r in rest if "crate::" not in r)+"\n"+x+call)
def one(j):
    n, code, more = j; n = n[-110:]; f = work/f"{n}.rs"
    if "#![feature" in code or re.search(r"\b(process::Command|TcpListener|UdpSocket|sleep\(|catch_unwind)", code): return None
    if not re.search(r"\bfn\s+main\s*\(", code): 
        inner = [l for l in code.split("\n") if l.startswith("#![")]; body = "\n".join(l for l in code.split("\n") if not l.startswith("#![")); body = re.sub(r"^\s*extern crate \w+;", "", body, flags=re.M)
        tail = re.search(r"Ok::<\((?:\)|.*?), *(.*)>\(.*\)\s*$", body.strip())
        code = "\n".join(inner)+("\nfn main() { fn inner() -> Result<(), impl core::fmt::Debug> {\n"+body+"\n} inner().unwrap() }\n" if tail else "\nfn main() {\n"+body+"\n}\n")
    ok = False
    for c in [code, more]:
        if not c: continue
        f.write_text(c); r = go(["rustc","--edition","2024","--cap-lints","allow","-C","debuginfo=0","--crate-name",n,"-o",str(work/f"{n}.rust"),str(f)], 60)
        if r[0] == 0: ok = True; code = c; break
    if not ok: return ("rust refuses", n, "", "")
    a = go([str(work/f"{n}.rust")], 30)
    if a[0] != 0: return ("rust fails", n, "", "")
    exe = work/f"{n}.rattle"; q = go(["build/rattle","build","--unproved","--crate-name",n,"--output",str(exe),"--library-crates",",".join(CR),*LIB,f"{n}={f},core,std"], 90)
    if q[0] != 0:
        t = q[1]+q[2]; res = ("no build", n, next((l for l in t.splitlines() if "error" in l or "panicked" in l), str(q[0]))[:170], "")
        if "panicked" in t or "internal" in t or q[0] == "timeout" or (isinstance(q[0], int) and q[0] < 0): res = ("CRASH", n, f"{q[0]} {t[-400:]}", code)
    else:
        b = go([str(exe)], 60)
        if b[0] != 0: res = ("FAILS", n, f"exit {b[0]} {b[2][-420:]}", code)
        elif a[1] != b[1]: res = ("PRINTS", n, f"--- rust\n{a[1][:300]}\n--- rattle\n{b[1][:300]}", code)
        else: res = ("same", n, "", "")
    for x in (exe, work/f"{n}.rust"): x.unlink(missing_ok=True)
    return res
def safe(j):
    try: return one(j)
    except Exception as e: return ("MY MISTAKE", j[0], repr(e), "")
if __name__ == "__main__":
    work.mkdir(parents=True, exist_ok=True); J = [j for i, j in enumerate(jobs()) if i % parts == part]
    if parts == 1 and part == 0 and len(sys.argv) > 3: pass
    print(len(J), "programs", flush=True)
    with cf.ThreadPoolExecutor(4) as ex: res = [r for r in ex.map(safe, J) if r]
    print("=====LIBRARY=====", dict(collections.Counter(r[0] for r in res)))
    (work/"all.json").write_text(json.dumps([r for r in res if r[0] not in ("same","rust refuses")]))
    for kind in ("MY MISTAKE","FAILS","PRINTS","CRASH"):
        for k, n, note, code in res:
            if k == kind: print(f"@@ {kind} {n} {note}")
