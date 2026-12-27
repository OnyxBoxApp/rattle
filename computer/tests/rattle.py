# Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
# Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
"""Runs the real Rattle through the program, on Linux with RATTLE_HOME set: python3 tests/rattle.py PROGRAM"""
import http.client, json, re, subprocess, sys, tempfile
X = sys.argv[1]; H = tempfile.mkdtemp(); bad = 0
def is_(n, v):
    global bad
    bad += not v; print(("ok    " if v else "WRONG ") + n)
p = subprocess.Popen([X, "--no-open", "--home", H], stdout=subprocess.PIPE, text=True)
port, key = re.search(r":(\d+)/#(\w+)", p.stdout.readline()).groups()
def ask(how, path, body=b""):
    q = http.client.HTTPConnection("127.0.0.1", int(port), timeout=600); q.request(how, path, body, {"x-key": key}); return q.getresponse()
def run(code):
    r = ask("POST", "/go?do=try-rattle", code.encode()); t = r.read().decode()
    if r.status != 200: return None, t
    r = ask("GET", "/live"); o = []
    while True:
        l = r.readline().decode().rstrip("\n")
        if l.startswith("event: stop"): return int(r.readline().decode()[6:]), "\n".join(o)
        if l.startswith("data: ["): o.append(json.loads(l[6:])[1])
try:
    a = json.loads(ask("GET", "/about").read()); is_("it finds Rattle", a["rattle"] and a["os"] == "linux")
    c, t = run('fn main() { println!("it ran {}", 6); }\n'); print(t[-1500:]); is_("good Rattle code builds and runs", c == 0 and "it ran 6" in t)
    c, t = run('fn main() { let n: u32; println!("{}", n); }\n'); print(t[-1500:]); is_("broken Rattle code is refused", c not in (0, None) and "error:" in t and "-->" in t)
    r = subprocess.run([X, "read"], input=t, capture_output=True, text=True).stdout; is_("the screen reads its error", '"k":"err"' in r and '"line":1' in r)
finally: p.kill()
sys.exit(bad > 0)
