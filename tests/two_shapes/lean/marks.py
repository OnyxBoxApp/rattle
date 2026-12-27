"""Compare AnTT's answers with Lean's: python3 marks.py WORK"""
import pathlib, sys
w=pathlib.Path(sys.argv[1]); q=(w/"quiz.txt").read_text().splitlines(); left={}
for r in (w/"w/left-out.tsv").read_text("utf-8").splitlines():
    a=r.split("\t"); left[a[0]]=a[-1]
ok=[l.split()[1].strip(":") for l in (w/"asked.txt").read_text().splitlines() if l.startswith("ok ")]
passed="PASSED" in (w/"check.log").read_text()
lost=[i for i in ok if f"yes_{i}" in left]; kept=[i for i in ok if f"no_{i}" not in left]
print(f"=====MARKS===== verdict {passed}; asked {len(ok)}; true ones refused {len(lost)}; FALSE ONES KEPT {len(kept)}")
for i in kept: print("FALSE KEPT", i, q[int(i)])
for i in lost: print("TRUE REFUSED", i, q[int(i)][:600], "\n     ", left[f"yes_{i}"][:300])
other=[(k,v) for k,v in left.items() if not k.startswith(("yes_","no_")) and not v.startswith("uses ")]
for k,v in other[:40]: print("LEFT OUT", k, v[:300])
