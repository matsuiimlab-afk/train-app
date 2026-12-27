"""どこでも駅メロ(ekimero.com)の路線ページに、アプリの各駅の「目印」(<section id="s-駅名">)があるかを調べて、
index.html の ekimeroData を書き換える。

使い方:  python tools/check_ekimero.py  （続けて python tools/update_demo_data.py）
- 路線を追加した時や、駅メロの画面が違う駅を表示するようになった時に実行する。
- どこでも駅メロのページ名がアプリの路線名と違う場合は PAGE_NAME に追記する。
- 音声ファイルには触れない（サイトの規約）。見るのは路線ページのHTMLだけ。"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
INDEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "index.html")
# アプリの路線名 -> どこでも駅メロの路線ページ名（同じなら書かなくてよい）
PAGE_NAME = {"中央線": "中央快速線", "京浜東北線": "京浜東北・根岸線",
             "総武線（各駅停車）": "中央・総武緩行線", "埼京線": "埼京・川越線",
             "常磐線（快速）": "常磐線", "常磐線（各駅停車）": "常磐緩行線",
             "川越線・八高線": "川越・八高線"}


def app_lines(html):
    """index.html の masterData から [(路線名, [駅名...]), ...] を取り出す。"""
    return [(m.group(1), re.findall(r'\{\s*jp:"([^"]+)"', m.group(2)))
            for m in re.finditer(r'\n              name: "([^"]+)",.*?stations: \[(.*?)\n              \]', html, re.S)]


def site_stations(page):
    """路線ページにある駅名の一覧。ページが無ければ None。"""
    url = "https://ekimero.com/lines/" + urllib.parse.quote(page) + "/"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            body = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    names = [urllib.parse.unquote(x) for x in re.findall(r'<section id="s-([^"]+)"', body)]
    assert names, page + ": 駅の目印が見つかりません（サイトの作りが変わった可能性。index.html は書き換えていません）"
    return names


def main():
    html = open(INDEX, encoding="utf-8").read()
    blocks = []
    for name, stations in app_lines(html):
        page = PAGE_NAME.get(name, name)
        site = site_stations(page)
        if site is None:
            print("どこでも駅メロにページなし:", name)
            continue
        names = {}      # サイトでの名前が違う駅（「大久保 (東京都)」など）と、サイトに無い駅(null)だけを書く
        for s in stations:
            if s not in site:
                names[s] = next((x for x in site if x.startswith(s + " (")), None)
        print("%s: %d駅" % (name, len(stations)), names or "")
        extra = ", names:" + json.dumps(names, ensure_ascii=False) if names else ""
        blocks.append('      "%s": { page:"%s"%s }' % (name, page, extra))
    i = html.index("    const ekimeroData = {")
    j = html.index("    };\n", i) + len("    };\n")
    html = html[:i] + "    const ekimeroData = {\n" + ",\n".join(blocks) + "\n    };\n" + html[j:]
    open(INDEX, "w", encoding="utf-8", newline="\n").write(html)
    print("index.html の ekimeroData を更新しました（%d路線）" % len(blocks))


if __name__ == "__main__":
    main()
