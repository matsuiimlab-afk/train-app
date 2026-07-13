# 多路線 駅看板 PWA — 仕様書

最終更新: 2026-07-13

## 概要

鉄道の駅の発車案内看板を模したPWA(Progressive Web App)。
JR東日本・東京メトロの複数路線から1つを選び、「次の駅」「ランダム」ボタンで
仮想的に駅を進めながら、駅名(漢字/ひらがな/ローマ字)・乗換案内・進行方向を
表示する。ホーム画面に追加してオフラインでも動作する。

公開URL: https://matsuiimlab-afk.github.io/train-app/
リポジトリ: https://github.com/matsuiimlab-afk/train-app (Public)

## 経緯・元になったアプリ

このリポジトリには3つのアプリが同居している。

- `trainapli/` — 元祖。山手線1路線のみの単路線版。駅看板デザイン(JR風の
  ダークテーマ、ひらがな/ローマ字表示、外回り/内回りトグル、乗換ピル+ふりがな、
  発車音)の完成度が高く、今回のベースデザインとして採用した。
- `trainapli3/` — 複数路線を選べるようにする実験版。操作面の発想
  (事業者/路線セレクトボックス)は今回に引き継いだが、UIの作り込みは
  `trainapli` に劣り、データも一部の路線のみの試作段階だった。
  なお `trainapli3` は当初 `stations.json` を `fetch()` で読もうとしたが、
  `file://` で直接開くとCORSで失敗するため、データをJS内に直書きする方式に
  変更した経緯がある（ソースコード中のコメントに記録あり）。
- ルート直下(本ドキュメントが指す「本体」) — 上記2つを統合した最新版。
  `trainapli` の見た目・機能を土台にしつつ、`trainapli3` の「路線を選べる」
  仕組みを本格的なデータ構造で実装し直したもの。

## ファイル構成

```
trainaplimax/                  (= リポジトリルート)
├── index.html                 本体アプリ（UI・路線データ・ロジックを1ファイルに集約）
├── manifest.webmanifest       PWAマニフェスト
├── sw.js                      Service Worker（オフラインキャッシュ）
├── sounds/
│   └── depart.mp3             発車音（全路線共通）
├── .gitignore                 .claude/ ローカル設定を除外
├── trainapli/                 参考: 単路線(山手線)版オリジナル
├── trainapli3/                参考: 複数路線プロトタイプ版
├── SPEC.md                    本ファイル
└── CONVERSATION_LOG.md        開発時のセッションログ
```

データは `stations.json` のような外部ファイルには分離せず、`index.html` 内の
`masterData` 定数にJavaScriptとして直書きしている（理由は上記の
`trainapli3` の経緯を踏襲したもの）。

## データモデル

`index.html` 内 `const masterData` の構造:

```js
masterData = {
  operators: [
    {
      name: "JR東日本",       // 事業者名（セレクトボックスのoptgroupラベル）
      lines: [
        {
          name: "山手線",              // 路線名
          color: "#1a8f4b",            // 路線カラー（HEX。UI全体の配色に使用）
          loop: true,                  // true=環状線 / false=終端で折り返す路線
          stations: [
            {
              jp: "東京",               // 駅名（漢字）
              kana: "とうきょう",       // ふりがな
              ro: "TOKYO",              // ローマ字
              transfer: [               // 乗換路線（無い場合は省略可、内部で ["—"] 扱い）
                { name: "丸ノ内線", kana: "まるのうちせん" },
                // ...
              ]
            },
            // ... 駅を順番に列挙（環状線は始点に戻る手前まで、非環状線は終点まで）
          ]
        },
        // ... 同一事業者の他路線
      ]
    },
    // ... 他事業者
  ]
}
```

### transfer（乗換）の正規化ルール

- 配列が空 / 未指定 → 表示は `["—"]`（乗換なしを表すダッシュ1件）
- 旧形式として文字列（`"—"` など）も許容（`isDash()` で判定）
- 通常形式は `{name, kana}` のオブジェクト。`kana` があれば駅名の下に
  小さくふりがなを添える。

## 収録路線（2026-07-13時点、5路線）

| 事業者 | 路線 | 駅数 | 種別 | 路線カラー |
|---|---|---|---|---|
| JR東日本 | 山手線 | 30 | 環状線(loop:true) | `#1a8f4b`（緑） |
| JR東日本 | 中央線 | 24 | 非環状（東京⇔高尾） | `#f15a22`（オレンジ） |
| 東京メトロ | 銀座線 | 19 | 非環状（渋谷⇔浅草） | `#ff9500`（黄橙） |
| 東京メトロ | 丸ノ内線 | 24 | 非環状（荻窪⇔池袋） | `#f62e36`（赤） |
| 東京メトロ | 有楽町線 | 24 | 非環状（和光市⇔新木場） | `#c1a470`（ゴールド） |

すべての路線で全駅に乗換情報を網羅しているわけではなく、主要な乗換駅のみ
記載している（小規模な駅は `"—"` 表示）。

## 主要ロジック（index.html 内 JavaScript）

### 状態変数

- `currentOperator` / `currentLine` — 選択中の事業者・路線オブジェクト
- `currentStations` — 選択中路線の駅配列（`currentLine.stations` の参照）
- `idx` — 現在の駅インデックス
- `reversed` — 進行方向フラグ。環状線では「外回り/内回り」、非環状線では
  「終点駅名＋方面」の表示切り替えに使う

### 路線切り替え: `loadLine(opIdx, lineIdx)`

- `idx = 0`, `reversed = false` にリセット
- CSS変数 `--line-color` と `<meta name="theme-color">` を路線カラーに更新
  （ボタン・リング・バッジなどのUIが自動で色替わりする。`color-mix()` を
  多用しており、対応ブラウザは概ねモダンブラウザ全般＝iOS Safari 16.2+等）
- ヘッダーの事業者名・路線名テキストを更新
- `render()` を呼んで画面を再描画

### 駅送り: `step()`

- 環状線（`loop:true`）: `idx` を `%` 演算でループさせる
- 非環状線: 終端（配列の先頭 or 末尾）を超えようとしたら `reversed` を
  自動反転して折り返す（実際の電車の終着駅での折り返しを再現）。
  UIのトグルスイッチ（`#dirToggle`）表示もこのタイミングで同期される

### ボタン動作

- 「次の駅」(`nextBtn`) → 発車音再生 → `step()` → `render()`
- 「ランダム」(`randomBtn`) → 発車音再生 → ランダムな `idx` に移動 → `render()`
  （現在駅と同じにならないよう簡易的に回避）
- 方向トグル(`#dirToggle`) → `reversed` を手動で切り替え可能

### 描画: `render()`

- 駅名（漢字/ふりがな/ローマ字）、Next駅（現在の進行方向を考慮、非環状線の
  終端では「（終点）」表示）、乗換ピル一覧、方向バッジを更新

## PWA / オフライン対応

- `manifest.webmanifest` — アプリ名「多路線 駅看板」、`display: standalone`、
  背景色/テーマカラー、Base64埋め込みのプレースホルダーアイコン
- `sw.js` — Cache名 `multiline-sign-v1`。キャッシュ対象は実在するファイルのみ
  （`index.html`, `manifest.webmanifest`, `sw.js`, `sounds/depart.mp3`）。
  ※元の `trainapli/sw.js` には実在しない駅別音声ファイル（`tokyo.mp3`等）が
  キャッシュリストに含まれており、`cache.addAll()` が失敗しうる潜在バグが
  あったため、本バージョンでは踏襲していない。
- Service WorkerはHTTPS（またはlocalhost）でのみ動作するため、GitHub Pages
  等の実サーバーへのデプロイが前提（`file://` では登録自体は試みるが、
  ブラウザによっては動作しない場合がある）

## 公開・配信

- GitHub Pages（`Deploy from a branch` / `main` / `/(root)`）で配信
- リポジトリはGitHub無料プランでPagesを使うために **Public** にしてある
  （元はPrivateで作成し、Pages有効化時に「Upgrade or make public」の
  制限に当たったため、Publicへ変更した経緯がある）
- iPhoneではSafariで公開URLを開き、共有メニューから「ホーム画面に追加」で
  PWAとしてインストール可能

## 新しい路線を追加する手順（今後の拡張用）

1. `index.html` 内 `masterData.operators` の該当事業者（無ければ新規追加）の
   `lines` 配列に路線オブジェクトを追加する
   - `name`, `color`（路線カラーのHEX）, `loop`（環状線かどうか）,
     `stations`（`jp`/`kana`/`ro`/`transfer` を持つ駅オブジェクトの配列）
2. 駅は実際の路線順に並べる（`loop:false` の場合、配列の先頭と末尾が
   両端の終着駅になる）
3. 主要な乗換駅にだけ `transfer` を書けば十分（全駅完全網羅は必須ではない）
4. `buildLineSelect()` がoptgroup/optionを自動生成するため、UI側の追加実装は不要
5. 変更後は `sw.js` の `CACHE` バージョン文字列（`multiline-sign-v1` など）を
   更新すると、既存ユーザーのService Workerキャッシュが確実に更新される
   （バージョン文字列を変えないと、オフラインキャッシュにより古い内容が
   表示され続ける場合がある）

## 動作確認方法（開発時に実施したテスト手法）

Node.js等のJSランタイムが使えない環境だったため、以下の方法で検証した。

1. `python -m http.server` でカレントディレクトリをローカル配信
2. Microsoft Edgeの `--headless=new --dump-dom` / `--screenshot` オプションで
   実際にページを描画し、DOM出力とスクリーンショットで見た目を確認
3. `index.html` の `<script>` 部分を抽出し、DOM骨格（`<body>`と`<style>`）ごと
   別ファイル（テストハーネス）に組み込んで、`assert()` ベースの簡易テストを
   ブラウザ上で実行（路線データの駅数、ループ路線の周回計算、非環状線の
   終端折り返し、乗換ピルの描画件数、CSS変数への路線カラー反映などを検証）
4. 検証用の一時ファイル（`_test_*.html`）はテスト後に削除し、リポジトリには
   含めていない
