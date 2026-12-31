"""Temporary: print the end of each failure as an annotation."""
import re, sys
text = open(sys.argv[1], errors="replace").read()
blocks = re.split(r"\n(?=FAIL|ok  )", text)
bad = [b for b in blocks if b.startswith("FAIL")]
short = []
for b in bad:
    lines = [l.strip() for l in b.splitlines()]
    where = [l for l in lines if "behaviour.py" in l]
    short.append(lines[0] + "\n  " + "\n  ".join([w.split(", ", 1)[-1] for w in where[-3:]] + lines[-2:])[:700])
if not short or not bad:
    short = [text[-3000:]]
body = f"{len(bad)} of {len(blocks)} failed\n" + "\n".join(short)
esc = lambda t: t.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
for i in range(0, min(len(body), 9 * 3500), 3500):
    print(f"::error title=part{i // 3500}::" + esc(body[i : i + 3500]))
