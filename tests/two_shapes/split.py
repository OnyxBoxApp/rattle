"""Split hunt/*.txt into one .rs per program: python3 split.py HUNT_DIR OUT_DIR"""
import pathlib, sys
src, out = map(pathlib.Path, sys.argv[1:3]); out.mkdir(parents=True, exist_ok=True)
for f in sorted(src.glob("*.txt")):
    name, body = None, []
    for line in f.read_text().splitlines() + ["//# "]:
        if line.startswith("//# "):
            if name: (out / f"{name}.rs").write_text("\n".join(body) + "\n")
            name, body = line[4:].strip(), []
        else: body.append(line)
print(len(list(out.glob("*.rs"))), "programs")
