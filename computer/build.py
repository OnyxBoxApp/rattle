# Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
# Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
"""Put the page together into one file: python3 build.py [WASM]. Everything it needs is inside it."""
import base64, json, pathlib, sys
import sign
H = pathlib.Path(__file__).parent; P = H/"page"; b64 = lambda p: base64.b64encode(p.read_bytes()).decode()
FONTS = [("Holodeck Grotesk",400,"HolodeckGrotesk"),("Holodeck Grotesk",500,"HolodeckGrotesk-Medium"),("Holodeck Grotesk",600,"HolodeckGrotesk-SemiBold"),("Holodeck Cut",600,"HolodeckCut-SemiBold"),("Plasma Conduit Mono",400,"PlasmaConduitMono"),("Assimilated Gothic",400,"AssimilatedGothic")]
css = "".join(f'@font-face{{font-family:"{n}";font-weight:{w};src:url(data:font/woff2;base64,{b64(P/"fonts"/(f+".woff2"))})}}' for n,w,f in FONTS) + f':root{{--grain:url(data:image/webp;base64,{b64(P/"grain.webp")})}}' + (P/"os.css").read_text()
RUNS = [
 dict(key="build", name="The compiler builds itself", sub="4 hours, December 26", file="builds_itself.txt", speed="120", stages=True, id="QB-f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0", about="This is the real log from December 26, 2026. Rattle built itself from source on one of GitHub's free machines. You're watching a recording, faster than it happened. Slow it down any time.", link="github.com/OnyxBoxApp/rattle/actions/runs/51949818539"),
 dict(key="broken", name="Seven programs it refused", sub="Real errors, one at a time", file="broken.txt", speed="1", about="We gave the compiler more than two thousand programs to see what gets past it. These seven are ones it caught, in its own words. They're shown five seconds apart so that you can read them."),
 dict(key="fix", name="What we fixed", sub="The original, then ours", file="the_fix.txt", speed="1", about="The same checks on Anthropic's original and then on our copy. Some claims are false and have to be refused. Some are true and have to pass. The results are from GitHub's own logs, and they're spaced out here so that you can follow.", link="github.com/OnyxBoxApp/rattle/blob/fixed/TESTS.md"),
]
for r in RUNS: r["text"] = (H/"runs"/r.pop("file")).read_text()
t = (P/"index.html").read_text()
for k, v in (("/*CSS*/", css), ("/*WASM*/", b64(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else P/"engine.wasm")), ("/*RUNS*/", json.dumps(RUNS, ensure_ascii=False, separators=(",",":")).replace("</", "<\\/")), ("/*JS*/", (P/"os.js").read_text()), ("/*ROOT*/", sign.root()), ("/*LEGAL*/", json.dumps("\n\n".join((H/f).read_text() for f in ("NOTICE", "THIRD_PARTY.md", "LICENSE", "page/fonts/geist.txt", "page/fonts/geistmono.txt", "page/fonts/leaguegothic.txt"))).replace("</", "<\\/"))): t = t.replace(k, v, 1)
(P/"built.html").write_text(t); print("page", len(t.encode()))
