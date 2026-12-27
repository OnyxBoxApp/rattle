# Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
# Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
"""Starts the program with a home of its own and tries every door: python3 tests/door.py PROGRAM"""
import unicodedata,subprocess,sys,tempfile,json,re,time,http.client,threading,os,pathlib,http.server,hashlib
[os.environ.pop(k) for k in list(os.environ) if k.startswith("CARGO_")]  # so that this shell's own settings don't leak in
X=sys.argv[1]; H=tempfile.mkdtemp(); ok=bad=0
def is_(n,v):
    global ok,bad
    ok+=bool(v); bad+=not v; print(("ok    " if v else "WRONG ")+n)
P=pathlib.Path(H,"proj"); (P/"src").mkdir(parents=True); (P/"Cargo.toml").write_text('[package]\nname="proj"\nversion="0.1.0"\nedition="2021"\n'); (P/"src/main.rs").write_text('fn main(){ let x = 1; println!("hi"); }\n#[test] fn good(){}\n#[test] fn sad(){ assert_eq!(1,2) }\n')
p=subprocess.Popen([X,str(P),"--no-open","--home",H],stdout=subprocess.PIPE,text=True); l=p.stdout.readline(); port,key=re.search(r":(\d+)/#(\w+)",l).groups(); port=int(port)
def c(m,path,b=None,k=0,host=None,**h):
    k=key if k==0 else k
    q=http.client.HTTPConnection("127.0.0.1",port,timeout=60); h={a.replace("_","-"):v for a,v in h.items()}
    if k: h["x-key"]=k
    if host: h["Host"]=host
    q.request(m,path,b.encode() if isinstance(b,str) else b,h); r=q.getresponse(); return r.status,r.read().decode(errors="replace")
pile=[]
def run(what,b=""):
    """Starts it, then reads the live stream until it stops."""
    q=http.client.HTTPConnection("127.0.0.1",port,timeout=90); s,t=c("POST","/go?do="+what,b)
    if s!=200: return None,t
    q.request("GET","/live",headers={"x-key":key}); r=q.getresponse(); o=[]
    while True:
        l=r.readline().decode().rstrip("\n")
        if l=="event: pile": pile.append(r.readline().decode()[6:]); continue
        if l.startswith("event: stop"): code=int(r.readline().decode()[6:]); q.close(); return code,"\n".join(o)
        if l.startswith("data: ["): o.append(json.loads(l[6:])[1])
try:
    s,t=c("GET","/",k=None); is_("the page opens, with its license in it",s==200 and "PATHFINDER" in t and "AFFERO" in t and "Built from Onyx Rattle" in t)
    is_("no key, no answer",c("GET","/about",k=None)[0]==403); is_("a wrong key, no answer",c("GET","/about",k="0"*32)[0]==403)
    is_("another site's name, no answer",c("GET","/about",host="evil.example")[0]==403)
    is_("another site's page, no answer",c("GET","/about",Origin="https://evil.example")[0]==403)
    a=json.loads(c("GET","/about")[1]); is_("it knows Rust and the project",a["rust"].startswith("rustc") and a["kind"]=="cargo" and a["folder"]=="proj")
    is_("its own Signal ID is right",a["id"]=="QB-"+hashlib.sha256(open(X,"rb").read()).hexdigest())
    is_("a body that is too big is refused",c("POST","/go?do=try",None,Content_Length="99999999")[0]==413)
    q,t=run("try",'fn main(){ println!("it ran 6"); }'); is_("good code runs",q==0 and "it ran 6" in t)
    q,t=run("try",'fn main(){ let s=String::new(); drop(s); println!("{s}"); }'); is_("broken code is refused",q==1 and "E0382" in t)
    q,t=run("check"); is_("cargo check works, with its warning",q==0 and "unused variable" in t)
    q,t=run("test"); is_("cargo test shows the test that fails",q not in(0,None) and "sad ... FAILED" in t and "good ... ok" in t)
    is_("a project can't be told to do anything else",run("publish")[0] is None)
    c("POST","/go?do=try",'fn main(){ loop{ std::thread::sleep(std::time::Duration::from_secs(1)) } }'); time.sleep(3.5); c("POST","/stop",""); time.sleep(.6)
    is_("stop really stops it",not subprocess.run(["pgrep","-f",H+"/try/main"],capture_output=True).stdout)
    is_("a file of the project can be read",c("GET","/code?n=src/main.rs")[0]==200); is_("a file outside it can't",c("GET","/code?n=../../../../etc/hosts")[0]==400 and c("GET","/code?n=/etc/hosts")[0]==400)
    # recycling
    q,t=run("build"); is_("a build works",q==0)
    a=json.loads(c("GET","/about")[1]); is_("the pieces are in the shared pile, and the program is in the project",a["shares"] and a["pile"]>0 and (P/"target/debug/proj").is_file() and not (P/"target/debug/deps").exists())
    is_("a project without old scraps has none",a["scraps"]==0)
    subprocess.run(["cargo","build","-q"],cwd=P,stderr=subprocess.DEVNULL,env={k:v for k,v in os.environ.items() if not k.startswith("CARGO_")}); a=json.loads(c("GET","/about")[1]); is_("old scraps are seen",a["scraps"]>0)
    g=json.loads(c("POST","/clear","")[1])["gone"]; is_("they clear, and the finished program stays",g==a["scraps"] and (P/"target/debug/proj").is_file() and not (P/"target/debug/deps").exists())
    q,t=run("small-build"); m=json.loads(pile[-1]); is_("the smallest build works, and its program runs",q==0 and m["bytes"]==(P/"target/release/proj").stat().st_size and subprocess.run([P/"target/release/proj"],capture_output=True,text=True).stdout=="hi\n")
    is_("cargo's own lines aren't on the screen",'"reason"' not in t)
    # Spore size
    (P/".env").write_text("KEY=1"); (P/"my.pem").write_text("k"); (P/"go.sh").write_text("#!/bin/sh\necho hey\n"); (P/"go.sh").chmod(0o755); os.symlink("/etc/hosts",P/"link"); (P/("deep/"+"n"*90)).mkdir(parents=True); (P/("deep/"+"n"*90)/"é long.txt").write_text("deep")
    d=json.loads(c("POST","/small","")[1]); is_("secrets, links and builds are left out",{".env","my.pem","link","target"}<=set(d["left"]))
    X2=pathlib.Path(H)/"tar"; X2.mkdir(); subprocess.run(["tar","xjf",d["at"],"-C",str(X2)],check=True); src={str(f.relative_to(P)):f.read_bytes() for f in P.rglob("*") if f.is_file() and not f.is_symlink() and "target" not in f.parts and f.name not in(".env","my.pem")}
    N=lambda s:unicodedata.normalize("NFC",str(s)); src={N(k):v for k,v in src.items()}; got={N(f.relative_to(X2)):f.read_bytes() for f in X2.rglob("*") if f.is_file()}; is_("the computer's own tar opens it, and every file is the same",got==src and os.access(X2/"go.sh",os.X_OK) and d["files"]==len(src))
    import bz2; is_("so does another bzip2",len(bz2.decompress(open(d["at"],"rb").read()))%512==0)
    d2=json.loads(c("POST","/small","")[1]); is_("the same code gives the same Signal ID",d2["id"]==d["id"]=="QB-"+hashlib.sha256(open(d["at"],"rb").read()).hexdigest())
    # the brain: a pretend one on this computer
    seen=[]
    class B(http.server.BaseHTTPRequestHandler):
        protocol_version="HTTP/1.1"
        def log_message(s,*a): pass
        def do_GET(s): b=b'{"data":[{"id":"pretend"}]}'; s.send_response(200); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)
        def do_POST(s):
            seen.append((s.headers.get("Authorization"),s.rfile.read(int(s.headers["Content-Length"])))); s.send_response(200); s.send_header("Transfer-Encoding","chunked"); s.end_headers()
            for w in("It ","works"): d=("data: "+json.dumps({"choices":[{"delta":{"content":w}}]})+"\n\n").encode(); s.wfile.write(b"%x\r\n%s\r\n"%(len(d),d))
            s.wfile.write(b"0\r\n\r\n")
    g=http.server.ThreadingHTTPServer(("127.0.0.1",0),B); threading.Thread(target=g.serve_forever,daemon=True).start(); U=f"http://127.0.0.1:{g.server_port}"
    is_("the brain is found",c("POST","/brain",U+"\n/v1/models\n\n")==(200,'{"data":[{"id":"pretend"}]}'))
    s,t=c("POST","/brain",U+"\n/v1/chat/completions\nsecret\n{\"a\":1}"); is_("it answers in pieces, and gets only what was sent",s==200 and t.count("data: ")==2 and seen==[("Bearer secret",b'{"a":1}')])
    is_("a brain outside the house is never called",all(c("POST","/brain",u+"\n/v1/models\n\n")[0]==400 for u in("http://1.1.1.1","https://127.0.0.1","http://169.254.169.254","http://x@127.0.0.1","file:///etc/hosts")))
    is_("no other path of it can be asked",c("POST","/brain",U+"\n/api/delete\n\n{}")[0]==400)
    small=d["at"]
finally: p.kill()
p=subprocess.Popen([X,small,"--no-open","--home",H],stdout=subprocess.PIPE,text=True); l=p.stdout.readline(); port,key=re.search(r":(\d+)/#(\w+)",l).groups(); port=int(port)
try: q,t=run("run"); is_("the packed project opens and runs",q==0 and "hi" in t); m=json.loads(pile[-1]); is_("and it is under the limit",m["size"]<m["most"])
finally: p.kill()
z=pathlib.Path(H)/"bad-small.tar.bz2"; z.write_bytes(open(small,"rb").read()[:-50]); r=subprocess.run([X,str(z),"--no-open","--home",H],capture_output=True,text=True,timeout=20); is_("a damaged one is refused",r.returncode==2 and not list((pathlib.Path(H)/"open").rglob("bad")))
r=subprocess.run([X,"read"],input="error[E0382]: borrow of moved value\n --> a.rs:1:2\n  |\n1 | x\n  | ^\n\n",capture_output=True,text=True); is_("a log can be read on its own",'"k":"err"' in r.stdout and "E0382" in r.stdout)
print(f"{ok} right, {bad} wrong"); sys.exit(bad>0)
