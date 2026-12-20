"""本体(index.html)の全路線データを、電車アニメーションのデモ(demo/index.html)の LINES に取り込む。

使い方:  python tools/update_demo_data.py
本体に路線を足した時や、measure_ekimero.py で駅メロ枠の位置を測り直した時に実行する。"""
import json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "demo", "index.html")
UNDERGROUND = {"東京メトロ"}      # 背景を地下のホームにする事業者

src = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
pos_src = src[src.index("const ekimeroData = {"):]
pos_src = pos_src[:pos_src.index("\n    };")]
operators = [(m.start(), m.group(1)) for m in re.finditer(r'\n {10}name: "([^"]+)",\s*lines: \[', src)]
assert operators, "事業者が読み取れません"

lines = []
for m in re.finditer(r'\n {14}name: "([^"]+)",\s*color: "(#\w{6})",\s*loop: (true|false),\s*stations: \[(.*?)\n {14}\]', src, re.S):
    name, color, loop, body = m.groups()
    op = [o for at, o in operators if at < m.start()][-1]
    stations = []
    for chunk in re.split(r'(?=\{\s*jp:")', body)[1:]:
        head = re.match(r'\{\s*jp:"([^"]+)",\s*kana:"([^"]+)",\s*ro:"([^"]+)"', chunk)
        stations.append([*head.groups(), re.findall(r'name:\s*"([^"]+)",\s*kana:\s*"([^"]*)"', chunk)])
    e = re.search(r'"%s": \{ page:"([^"]+)", height:(\d+),\s*pos:\{(.*?)\} \}' % re.escape(name), pos_src, re.S)
    pos = {a: [int(y), int(h)] for a, y, h in re.findall(r'"([^"]+)":\[(\d+),(\d+)\]', e.group(3))} if e else {}
    lines.append(dict(op=op, name=name, color=color, loop=loop == "true", under=op in UNDERGROUND,
                      page=e.group(1) if e else None, height=int(e.group(2)) if e else 0, pos=pos, st=stations))
assert len(lines) == len(re.findall(r"\n {14}stations: \[", src)), "読み取れていない路線があります"

html = open(DEMO, encoding="utf-8").read()
data = "[\n" + ",\n".join(json.dumps(l, ensure_ascii=False, separators=(",", ":")) for l in lines) + "\n]"
i = html.index("const LINES = ["); j = html.index("\n];\n", i) + len("\n];\n")
html = html[:i] + "const LINES = " + data + ";\n" + html[j:]
open(DEMO, "w", encoding="utf-8", newline="\n").write(html)
print("%d路線・のべ%d駅を取り込みました（%.0fKB）" % (len(lines), sum(len(l["st"]) for l in lines), len(html.encode()) / 1024))
