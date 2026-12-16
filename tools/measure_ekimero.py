"""どこでも駅メロ(ekimero.com)の路線ページを幅390pxで描画し、各駅ブロックの縦位置と高さを測る。

使い方 (Windows, Microsoft Edge と Python の websockets が必要):
    python tools/measure_ekimero.py
出力: tools/ekimero_offsets.json  … index.html の ekimeroData をこの値で更新する。
サイトのレイアウトが変わって枠の位置がずれた時に使う。"""
import asyncio, json, subprocess, sys, time, urllib.request, urllib.parse, os
import websockets
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
HERE = os.path.dirname(os.path.abspath(__file__))
PROFDIR = os.environ.get("TEMP", HERE)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
WIDTH = 390  # index.html の EKIMERO_WIDTH と合わせる
LINES = ["山手線", "中央快速線", "銀座線", "丸ノ内線", "有楽町線"]
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
prof = os.path.join(PROFDIR, "ekimero_measure_%d" % os.getpid())
edge = subprocess.Popen([EDGE, "--headless=new", "--remote-debugging-port=9336", "--user-data-dir=" + prof,
                         "--window-size=500,900", "about:blank"])

def targets():
    for _ in range(40):
        try:
            return json.load(urllib.request.urlopen("http://127.0.0.1:9336/json"))
        except Exception:
            time.sleep(0.5)

async def main():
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
        for line in LINES:
            await cmd("Page.navigate", url="https://ekimero.com/lines/" + urllib.parse.quote(line) + "/")
            await asyncio.sleep(4)
            await ev("document.fonts.ready.then(()=>true)")
            await asyncio.sleep(1)
            r = await ev("""(()=>{
              const st=[...document.querySelectorAll('.station-block')].map(b=>{
                const nm=(b.querySelector('.station-block-name')||{}).textContent||'';
                const r=b.getBoundingClientRect();
                return [nm.trim(), Math.round(r.top + scrollY), Math.round(r.height)];});
              return {height: document.documentElement.scrollHeight, stations: st};})()""")
            out[line] = r
            print(line, r["height"], len(r["stations"]), r["stations"][:3], r["stations"][-1:])
        json.dump(out, open(os.path.join(HERE, "ekimero_offsets.json"), "w", encoding="utf-8"), ensure_ascii=False)

try:
    asyncio.run(main())
finally:
    subprocess.run(["taskkill", "/PID", str(edge.pid), "/T", "/F"], capture_output=True)
