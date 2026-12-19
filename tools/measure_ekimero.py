"""どこでも駅メロ(ekimero.com)の路線ページを幅390pxで描画し、各駅ブロックの縦位置と高さを測って、
index.html の ekimeroData を書き換える。

使い方 (Windows, Microsoft Edge と Python の websockets が必要):
    python tools/measure_ekimero.py
- 路線を追加した時: index.html に路線を足してから実行すると、その路線の駅メロ枠も使えるようになる。
  （どこでも駅メロのページ名がアプリの路線名と違う場合は PAGE_NAME に追記する）
- サイトのレイアウトが変わって枠の位置がずれた時も、これを実行し直す。
測った生データは tools/ekimero_offsets.json に保存する。"""
import asyncio, json, re, subprocess, sys, time, urllib.request, urllib.parse, os
import websockets
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "..", "index.html")
PROFDIR = os.environ.get("TEMP", HERE)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
WIDTH = 390  # index.html の EKIMERO_WIDTH と合わせる
# アプリの路線名 -> どこでも駅メロの路線ページ名（同じなら書かなくてよい）
PAGE_NAME = {"中央線": "中央快速線", "京浜東北線": "京浜東北・根岸線",
             "総武線（各駅停車）": "中央・総武緩行線", "埼京線": "埼京・川越線",
             "常磐線（快速）": "常磐線", "常磐線（各駅停車）": "常磐緩行線",
             "川越線・八高線": "川越・八高線"}
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")


def app_lines(html):
    """index.html の masterData から [(路線名, [駅名...]), ...] を取り出す。"""
    out = []
    for m in re.finditer(r'\n              name: "([^"]+)",.*?stations: \[(.*?)\n              \]', html, re.S):
        out.append((m.group(1), re.findall(r'\{ jp:"([^"]+)"', m.group(2))))
    return out


def page_exists(page):
    url = "https://ekimero.com/lines/" + urllib.parse.quote(page) + "/"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20) as r:
            return r.status == 200
    except Exception:
        return False


def targets():
    for _ in range(40):
        try:
            return json.load(urllib.request.urlopen("http://127.0.0.1:9336/json"))
        except Exception:
            time.sleep(0.5)


async def measure(pages):
    t = [x for x in targets() if x["type"] == "page"][0]
    async with websockets.connect(t["webSocketDebuggerUrl"], max_size=50_000_000) as ws:
        n = 0
        async def cmd(method, **params):
            nonlocal n
            n += 1; my = n
            await ws.send(json.dumps({"id": my, "method": method, "params": params}))
            while True:
                m = json.loads(await ws.recv())
                if m.get("id") == my:
                    return m
        async def ev(expr):
            r = await cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
            return r["result"].get("result", {}).get("value")
        await cmd("Emulation.setDeviceMetricsOverride", width=WIDTH, height=800, deviceScaleFactor=2, mobile=True)
        await cmd("Emulation.setUserAgentOverride", userAgent=UA)
        out = {}
        for page in pages:
            await cmd("Page.navigate", url="https://ekimero.com/lines/" + urllib.parse.quote(page) + "/")
            await asyncio.sleep(4)
            await ev("document.fonts.ready.then(()=>true)")
            await asyncio.sleep(1)
            r = await ev("""(()=>{
              const st=[...document.querySelectorAll('.station-block')].map(b=>{
                const nm=(b.querySelector('.station-block-name')||{}).textContent||'';
                const r=b.getBoundingClientRect();
                return [nm.trim(), Math.round(r.top + scrollY), Math.round(r.height)];});
              return {height: document.documentElement.scrollHeight, stations: st};})()""")
            out[page] = r
            print("measured", page, r["height"], len(r["stations"]))
        return out


def main():
    html = open(INDEX, encoding="utf-8").read()
    lines = app_lines(html)
    pages = {}
    for name, _ in lines:
        page = PAGE_NAME.get(name, name)
        if page_exists(page):
            pages[name] = page
        else:
            print("どこでも駅メロにページなし（駅メロ枠なし）:", name)

    prof = os.path.join(PROFDIR, "ekimero_measure_%d" % os.getpid())
    edge = subprocess.Popen([EDGE, "--headless=new", "--remote-debugging-port=9336", "--user-data-dir=" + prof,
                             "--window-size=500,900", "about:blank"])
    try:
        offsets = asyncio.run(measure(sorted(set(pages.values()))))
    finally:
        subprocess.run(["taskkill", "/PID", str(edge.pid), "/T", "/F"], capture_output=True)
    json.dump(offsets, open(os.path.join(HERE, "ekimero_offsets.json"), "w", encoding="utf-8"), ensure_ascii=False)

    blocks = []
    for name, stations in lines:
        if name not in pages:
            continue
        d = offsets[pages[name]]
        pos = {n: (y, h) for n, y, h in d["stations"] if n != "その他"}
        missing = [s for s in stations if s not in pos]
        if missing:
            print("  %s: サイトに無い駅（枠なし）: %s" % (name, " ".join(missing)))
        body = ", ".join('"%s":[%d,%d]' % (s, pos[s][0], pos[s][1]) for s in stations if s in pos)
        blocks.append('      "%s": { page:"%s", height:%d,\n        pos:{ %s } }' % (name, pages[name], d["height"], body))
    new = "    const ekimeroData = {\n" + ",\n".join(blocks) + "\n    };\n"
    i = html.index("    const ekimeroData = {")
    j = html.index("    };\n", i) + len("    };\n")
    html = html[:i] + new + html[j:]
    open(INDEX, "w", encoding="utf-8").write(html)
    print("index.html の ekimeroData を更新しました（%d路線）" % len(blocks))


if __name__ == "__main__":
    main()
