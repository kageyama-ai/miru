# miru3D(見る) 0.2.0

> **人の判断と、第三の目。**
> 作る AI は、自分の作った物を甘く見ます。だから目を分けます。かわいい・変だを決めるのは人の目。その前に、作っていない AI の目がひととおり見て、こわれた所を拾っておきます。

Blender のキャラクターをブラウザで回して見て、気になる所を押して印を打ち、その印を AI にそのまま渡す道具です。

kikitoru(聞き取る)・omoidasu(思い出す)と並ぶ、「見る」の道具です。

3D のアバターを AI に直してもらう時、いちばん時間が溶けるのは「どこの事か」が伝わらない所です。「右目の目尻の、閉じた時に少し浮く所」と言葉で書いても、AI はどのオブジェクトの、どの頂点かを知りません。miru3D では、その所を押すだけで、オブジェクト名・頂点番号・座標・向き・瞬きの値・ひとこと・画面の絵が、1つの JSON になります。それを Claude Code や Codex への頼みに貼れば、AI は Blender の中の同じ所を指せます。

[English](#english) is at the bottom.

> **作ったばかりの最初の版です。** 作者の手元の1つのモデルでしか使い込んでいません。動かない所・分かりにくい所があれば、[Issue](https://github.com/kageyama-ai/miru3d/issues) で教えてください。

![miru3D で頭を回して、目を閉じさせて、印を打つ様子](docs/images/demo.gif)

![miru3D の画面。頭を回して、気になる所に印を3つ打った所](docs/images/screen.png)

*回して、押して、ひとこと。右の欄に印が並び、「AI 用にコピー」で AI に渡せます。*

![miru3D をはさんだ作業の流れ](docs/images/flow_ja.png)

```
あなたの .blend を保存 ─> miru3D が見張っていて Blender(裏で)で書き出す ─> ブラウザに出る
                                                                         │ 回す・並べる・瞬きを動かす
                                                                         ▼
          AI への頼みに貼る <─ 「AI 用にコピー」 <─ 印(JSON + 絵)が残る <─ 気になる所を押す
```

## 出来る事

- **見張って、すぐ出す**: 決めたフォルダ(またはファイル)の `.blend` が保存されるたびに、Blender を裏で起こして書き出し、ブラウザに出します。元の `.blend` は開くだけで、保存しません
- **回して見る**: 正面・左右 30/45/90°・下から、のボタン。遠近と正投影。髪だけ消す。灰の形(テクスチャを外して形だけ)。背景の色
- **瞬き**: シェイプキーの `Blink` など(名前は設定で変えられます)を、0 から 1 まで動かして見られます。ドライバで目や まつげ が付いて動く作りにも、だいたい付いていきます
- **並べる**: 前の版、または好きな版と、左右に並べて同じ向きで見られます
- **印を打つ**: 形を押すと、黄色の「?」が付いて、ひとことを書けます。「残す」で印1つが `data/marks.jsonl` に1行、画面の絵が `data/marks/` に残ります
- **AI に渡す**: 印ごとの「AI 用にコピー」で、短い説明と JSON と絵の場所がクリップボードに入ります。`python cli.py marks` でも出せます
- **見てほしい所**: AI(や人)が `cli.py look-add` で「ここを見て」を書くと、画面の右に出ます。押すと、その版・向き・瞬きへ飛びます
- **動いている手**: 作業している AI が `cli.py task-start` などで、今している事を書くと、画面の右に出ます
- **手本の絵を重ねる**(任意): 正面や横の手本の絵を、同じ枠で重ねて比べられます
- **AI の指摘**(任意・0.2.0): 作っていない AI(Gemini Decision 2)が、版をいくつかの向きから見て、網の穴・面の裏返り・ちらつき・飛び出し・テクスチャの伸び・浮いた部品・黒いしみ・左右のちがいを、はい/いいえで答えます。あやしい向きだけが右の欄に小さい絵つきで並び、押すとその向きへ回ります。鍵が無ければ欄は出ず、ほかは今まで通り動きます
- 画面の字は日本語と英語。右上のボタンで切り替えます

## 要る物

- Blender(確かめたのは 5.3)。入っている所を自動で探します。見つからない時は設定の `blender` に書きます
- Python 3.10 以上(足す物はありません。標準の物だけで動きます)
- WebGL の動くブラウザ。作者は Claude のデスクトップアプリの内蔵ブラウザ(会話の横のブラウザの枠)で見ています。AI と同じ画面を横に置いたまま、印を打って話せます。Chrome・Edge などでも動きます

確かめたのは Windows 11 だけです(macOS・Linux は未確認)。

## 入れ方(Claude Code に任せる)

Claude Code に、これを貼ります。

```
https://github.com/kageyama-ai/miru3d を clone して、README の「動かし方」の通りに、見本の .blend を作って miru3D を起こしてください。
起こしたら、ブラウザで http://127.0.0.1:5899/ を開き、見本の頭が出る所まで確かめてください。
そのあと、config.example.json を config.json に写し、watch に私の .blend の在りかを足してください(在りかは私に聞いてください)。
```

## 動かし方

```bash
git clone https://github.com/kageyama-ai/miru3d
cd miru3d

# 1. 見本の .blend を作る(Blender に標準で在る Suzanne に、瞬きのシェイプキーを足した物)
blender -b --factory-startup --python examples/make_sample.py -- examples/sample/suzanne_blink.blend

# 2. 起こす
python server.py
```

`blender` が PATH に無い時は、Blender の在りかをそのまま書きます(Windows なら `"C:/Program Files/Blender Foundation/Blender 5.3/blender.exe"` など)。

ブラウザで `http://127.0.0.1:5899/` を開きます。数秒で見本の頭が出ます。顔を押すと印が付きます。瞬きのつまみを動かすと、目が閉じます。

### 自分の .blend で使う

```bash
cp config.example.json config.json
```

`config.json` の `watch` に、自分の `.blend` のフォルダかファイルを足します。

```json
"watch": [
  { "label": "head", "path": "D:/models/my_character", "recursive": false }
]
```

設定は3秒ごとに読み直すので、起こし直しは要りません。1つだけ見たい時は、設定を書かずに `python server.py --watch D:/models/my_character/head.blend` でも動きます。

- 保存してから 6 秒、`.blend` が動かなくなったら書き出します。1本ずつ、新しい物から
- 初めて見るフォルダは、新しい順に3本だけ書き出します(昔の版を全部は出しません)
- `.blend1`・`@` を含む名前・`~` で始まる名前・`_tmp` を含む名前は見ません
- 書き出した版は `data/versions/` に、テクスチャは `data/tex/` に中身ごとに1つずつ残ります

## 画面の使い方

上の帯にボタン、真ん中に形、右に3つの欄(見てほしい所・印・動いている手)が在ります。

### 回す・寄せる・ずらす

| したい事 | 操作 |
| :- | :- |
| 回す | 左ボタンで引く(ペンなら、そのまま引く) |
| 寄せる・引く | ホイール。**ポインタ(ペン先)の在る所へ寄ります**。目尻に寄りたければ、目尻の上で回します |
| ずらす | 右ボタンで引く |
| 決まった向きへ | 上の「正面」「左 30・45・90」「右 30・45・90」「下から」 |
| タッチ | 1本指で回す・2本指で寄せる、ずらす |

画面の左下に、今の向き(左右°・上下°)と、見えている縦の大きさ(cm)が出ます。印にも同じ数が入ります。

### 見え方を切り替える

- **正投影**: 遠近を無くします。遠くの物が小さくならないので、手本の絵と大きさを比べる時や、左右で形を比べる時に使います。切ると、目で見た時に近い遠近に戻ります
- **髪**: 髪を消したり戻したりします。額・耳・うなじなど、髪に隠れた所を見る時に。どれが髪かは、名前で決めています(設定の `hair_re`)
- **灰の形**: テクスチャを外して、灰色の形だけにします。色に隠れていた でこぼこ・段・面の折れが、陰で見えます。色のにじみを見る時は切り、形を見る時は入れます
- **瞬き**: つまみを 0(開き)から 1(閉じ)まで動かします。途中で止めて、半目の形も見られます
- **背景**: 黒・灰・白。輪郭が見やすい色を選びます

### 版を選ぶ・並べる

- **版**: 見たい版を選びます。「いつも最新」に印が入っていると、新しい版が書き出されるたびに、自動でそれに替わります
- **並べる**: 「前の版」か好きな版を選ぶと、左に比べる版・右に今の版が並びます。回す・寄せる・瞬きは、両方いっしょに動きます。直す前と後を、同じ向きで見比べる時に使います

### 印を打つ

1. 「印を付ける」が入っている事を確かめます(入っていない間は、押しても印は付きません。回すだけにしたい時に切ります)
2. 気になる所を、形の上で押します(引かずに、短く押す)。黄色い「?」が付きます
3. ひとことを書いて「残す」(Enter でも)。書かなくても残せます。やめる時は「やめる」(Esc)
4. 右の「印」の欄に並びます。「この向きで見る」で、打った時の向きに戻ります
5. 「AI 用にコピー」で、その印を AI に渡せます。「消す」で外せます

「ほかの版の印も」を入れると、前の版に打った印も、今の版の上に出ます。直ったかどうかを、同じ所で確かめられます。

印は、形の上にしか付きません。何も無い所を押しても付きません。透けて切り抜かれた所(まつげの板の透明な所など)は、通り抜けて、その奥の形に付きます。

### 絵を残す

「絵を残す」は、印を打たずに、今の画面の絵だけを `data/marks/` へ残します。

### 手本の絵を重ねる

設定に手本の絵を書くと(下の「手本の絵」)、上の帯に「重ねる」と濃さのつまみが出ます。今の向きにいちばん近い手本の絵が、同じ枠で形の上に重なります。正面の絵なら「正面」を押して「正投影」にしてから重ねると、輪郭のずれがそのまま見えます。

### Claude のデスクトップアプリで使う時

作者は、会話の横の内蔵ブラウザで miru3D を開いています。印を打ったら、その場で「印を打ったよ」と言うだけで、AI が `data/marks.jsonl` と絵を読みに行けます。画面の絵に手で線や字を描き込んで会話へ送る事も出来るので、「ここからここまで」のような広い話は、描いて渡す方が早い時もあります。

## 印1つは、こういう JSON です

```json
{
 "id": "20261219_193557_0ea0",
 "time": "2026-12-19T19:35:57",
 "version": "sample__suzanne_blink__1219_193529",
 "version_name": "suzanne_blink.blend",
 "version_src": "D:\\models\\sample\\suzanne_blink.blend",
 "side": "main",
 "part": "Head",
 "material": "Skin",
 "group": "face",
 "vertex": 69,
 "vertex_is_original": true,
 "point_blender": [0.00025, -0.0787, 1.46886],
 "normal_blender": [0.2873, -0.7663, -0.5747],
 "view": {"az": 0, "el": 0, "ortho": false, "half_h_m": 0.12, "target_gl": [0, 1.5016, 0], "dist": 0.4813},
 "blink": 0.5,
 "hair": true,
 "gray": false,
 "note": "あごの先がとがりすぎ",
 "image": "D:\\miru3d\\data\\marks\\20261219_193557_0ea0.jpg"
}
```

| 項目 | 中身 |
| :- | :- |
| `part` | Blender のオブジェクト名 |
| `vertex` | 押した三角の角のうち、押した所にいちばん近い頂点の番号。Blender の編集モードで見る番号と同じです(下の「先に言っておく事」も見てください)。粗い網では、押した所から少し離れます。正確な所は `point_blender` です |
| `point_blender` | 押した所の、Blender の世界座標(m) |
| `normal_blender` | 押した面の向き(世界座標) |
| `view` | 見ていた向き。`az` = 左右の角度(0 が正面、+ がモデルの左 = Blender の +X 側)、`el` = 上下の角度、`half_h_m` = 見えていた縦の半分(m) |
| `blink` | その時の瞬きの値(0 開き 〜 1 閉じ) |
| `material`・`group` | 材質の名前と、miru3D が分けた組(`face`・`eye`・`hair`・`other`) |
| `version_src` | 書き出しの元の `.blend` |
| `image` | 印を打った時の画面の絵 |

## AI に渡すやり方

1. 印の「AI 用にコピー」を押す
2. Claude Code や Codex の入力欄に貼り、頼みを1行足す

貼るとこうなります。

````
次の印の所を見てください。part は Blender のオブジェクト名、vertex はその網の頂点番号、point_blender は Blender の世界座標(m)、view は見ていた向き、blink は瞬きの値(0 開き〜1 閉じ)です。

```json
{ ...上の JSON... }
```
画面の絵: D:\miru3d\data\marks\20261219_193557_0ea0.jpg

瞬き 1 の時に、この頂点のまわりが下まぶたから浮いています。Blink のシェイプキーで、この辺りを 1mm 下げてください。
````

絵の在りかも入るので、絵を開ける AI なら、同じ画面を見てから答えます。

まとめて渡す時は、コマンドで出せます。

```bash
python cli.py marks --last 3                 # 新しい3つ
python cli.py marks --version suzanne_blink  # その版の印だけ
```

1行が印1つの JSON です。絵の在りかは、そのまま開ける形に直して出します。

## 見てほしい所(AI から人へ)

逆の向きです。AI が直した後に「ここを見て」と頼むと、画面の右に黄色い枠で出ます。押すと、その版・向き・大きさ・瞬きで、並べる相手も付けて開きます。

```bash
python cli.py look-add "suzanne_blink" "瞬き 1 で、まぶたの隙間が消えたか" --az 20 --el 5 --blink 1 --size-cm 8 --compare "1219_193437" --focus Eye_L
python cli.py look-done <id>     # 済んだら消す(all で全部)
```

- 1つ目は版の名前の一部(`.blend` の名前)。在る中でいちばん新しい物を開きます
- `--size-cm` は見える縦の大きさ、`--focus` は真ん中に置くオブジェクト名の一部
- 「見た」の印は、そのブラウザの中だけに残ります

AI への頼みに「直したら `python cli.py look-add ...` で見てほしい所を書いて」と1行足すと、答えを画面で受け取れます。

## 動いている手

作業している AI に、今している事を書かせる欄です。

```bash
id=$(python cli.py task-start "Codex" "まぶたの直し" "瞬き 1 で隙間なし")
python cli.py task-update $id "シェイプキーを直している"
python cli.py task-end $id "直した。版 v12 を見てください"
```

済んだ物は 15 分で欄から消えます。

## 設定

`config.json`(無ければ `config.example.json`)。在りかは、設定ファイルからの相対でも書けます。

| 名前 | 既定 | 中身 |
| :- | :- | :- |
| `port` | 5899 | ふさがっていたら、次の空いている口で起きます(ログに出ます) |
| `blender` | 空 | 空なら自動で探します。環境変数 `MIRU_BLENDER` でも渡せます |
| `watch` | 見本のフォルダ | 見張るフォルダかファイル。`label` は版の名前の頭に付きます |
| `data_dir` | `data` | 書き出し・印・絵・ログを置く所 |
| `references`・`reference_frame` | 無し | 手本の絵(下) |
| `export.include_re`・`exclude_re` | 空 | 書き出すオブジェクトを名前で絞る(正規表現) |
| `export.face_re`・`eye_re`・`hair_re` | 英語の名前 | 組を分ける正規表現。オブジェクト名と材質名に当てます。`hair` は「髪」ボタンで消えます |
| `export.blink_shape_keys` | `Blink` など | 瞬きのシェイプキーの名前。前から順に、在る物を使います。左右が別のキーなら1組で書きます |
| `export.blink_samples` | 0.25〜1.0 | 瞬きの途中を何段で書き出すか |
| `export.disable_modifier_types` | `SUBSURF`・`MULTIRES` | 書き出す前に切るモディファイア。頂点番号を Blender の網とそろえるためです |
| `export.bake_vertex_colors` | 切 | 画像の無い材質(ノードだけの色)を、頂点の色に焼いて出す。`"groups": ["hair"]` のように組で選びます。`"type"` は `DIFFUSE` か `EMIT` |

### 手本の絵(任意)

正面や横の手本の絵を、右の欄に出して、画面に重ねて比べられます。

```json
"references": [
  { "key": "front", "label": "正面", "az": 0, "path": "refs/front.png" },
  { "key": "left", "label": "左", "az": 90, "path": "refs/left.png" }
],
"reference_frame": { "width_m": 0.4, "px": [2048, 1536], "center_height_m": 1.5 }
```

`reference_frame` は、手本の絵の横幅が何 m か、縦の真ん中が床から何 m か、です。これがあると「重ねる」で、正投影の同じ枠に合わせます。

## 先に言っておく事

- 確かめたのは Windows 11・Blender 5.3・Claude デスクトップアプリの内蔵ブラウザ(Chromium 系)だけです
- **頂点番号**: 頂点の数を変えるモディファイア(細分化など)は、書き出す前に切ります。ほかのモディファイア(ミラーなど)で数が変わる時は、番号はモディファイアの後の網の物になり、印に `vertex_is_original: false` が付きます。その時は、モディファイアを適用するか、`disable_modifier_types` に足してください
- **色は「だいたい」です**: 材質のノードをたどって、色の元の画像を1枚探すだけです。光・影・トゥーンの仕組みは再現しません(光の当たらない平らな色で出します)。画像の無い材質は灰色です(`bake_vertex_colors` で焼けます)
- 透けは、画像のアルファでの切り抜きだけです。半透明の重なりは正しく出ません
- **正面は Blender の -Y 側**(Blender の「前」の視点)と決め打ちです。+Y を向いたモデルは、「正面」で背中が出ます
- 髪や目の組み分けは、名前の正規表現だけです。名前の付け方が違うモデルでは、設定を直してください
- 瞬きのドライバは、別の瞬きのキーに付いて動く物だけ、そのままにします。それ以外のドライバが付いたキーは、ドライバを止めて値を直に入れます
- 大きな網(数十万頂点)は、書き出しと画面が重くなります。速さは確かめていません
- 鯖は `127.0.0.1` だけで聞きます。ほかの PC からは見られません。外へ送るのは「AI の指摘」を使った時の撮った絵と問いの文だけです(鍵が無ければ何も送りません)
- 「消す」は消し去りません。`data/marks/deleted/` と `data/marks_deleted.jsonl` へ移します

## AI の指摘(任意)

人が見る前に、作っていない AI の目でひととおり見ておく欄です。決めるのは人です。AI の答えは「ここを先に見て」という指差しです。

**使い方**

1. Google AI Studio で Gemini API の鍵を作り、環境変数 `GEMINI_API_KEY` に置きます(設定ファイルには書きません。miru3D も鍵をファイル・ログ・ブラウザへ出しません)
   - Windows: `setx GEMINI_API_KEY "<鍵>"` のあと、新しい端末で `python server.py`
   - macOS / Linux: `export GEMINI_API_KEY="<鍵>"` してから `python server.py`
2. 起こすとログに `ai check on` と出て、画面の右に「AI の指摘」の欄が出ます
3. 「AI に見せる」を押すと、今の版を、模型の大きさから決めた向き(全体の正面・ななめ・横・後ろ・下、顔の組が在れば顔の寄り、無ければ真ん中の寄り)で撮り、1枚ごとに1回 Decision 2 に聞きます
4. どれかの問いで「はい」の確からしさが `threshold` 以上だった絵だけが並びます。「この向きで見る」で、その向きと大きさへ回ります

> **自分のキャラを送る前に**: Gemini API の無料の枠で送った絵や文は、Google の製品の改良に使われます(Google の公式の料金表の「製品の改善に使用」の欄)。人に見せたくないキャラは、有料の枠で使うか、この欄を使わないでください。送るのは撮った絵と問いの文だけで、`.blend` や網そのものは送りません。

**設定**(`config.json` の `"ai"`。書かなければ下の既定)

| 名前 | 既定 | 中身 |
| :- | :- | :- |
| `enabled` | `true` | `false` で、鍵が在っても欄を出しません |
| `key_env` | `GEMINI_API_KEY` | 鍵を読む環境変数の名前 |
| `model` | `gemini-decision-2` | 聞く型 |
| `auto` | `false` | `true` で、まだ見せていない版を出した時に自分で見せます(送る事になるので既定は切) |
| `max_calls_per_check` | 8 | 1回に聞く数(=撮る絵の数)の上限 |
| `max_calls_per_day` | 40 | 1日に聞く数の上限(`data/ai/usage.json` で数えます) |
| `threshold` | 0.6 | この確からしさ以上の「はい」を、あやしいとして出します |
| `image_size` | 768 | 撮る絵の一辺(ブラウザの枠より大きくはなりません) |
| `context` | 空 | 問いの前に足す一言(例: 「アニメ調の顔。頬の赤みは意図した物」) |
| `questions` | 下の8問 | 問いの一覧。書くと既定と入れ替わります |

既定の問いは `hole`(穴・破れ)・`inside_out`(面の裏返り)・`flicker`(重なってちらつく所)・`spike`(飛び出した網)・`texture`(テクスチャの伸び・つなぎ目)・`floating`(浮いた・貼りつけた部品)・`dark_stain`(影の黒いしみ)・`asymmetry`(左右のちがい、正面の絵だけ)です。中身は `ai_check.py` の `DEFAULT_QUESTIONS` にあります。足す・外すには、それを写して `questions` に書きます。

```json
"ai": {
  "max_calls_per_check": 6,
  "questions": [
    { "key": "hole", "ja": "穴・破れ", "en": "Hole / tear",
      "q": "Is there a hole or tear in the model's surface where the background shows through?",
      "yes": "a hole is visible", "no": "the surface is closed" },
    { "key": "collar", "ja": "襟の食い込み", "en": "Collar clipping", "tags": ["front", "three_quarter"],
      "q": "Does the skin poke through the collar of the clothing?" , "yes": "skin pokes through", "no": "no poke-through" }
  ]
}
```

`tags` を書くと、その向きの絵にだけ聞きます(`whole`・`face`・`detail`・`front`・`three_quarter`・`side`・`back`・`above`・`below`)。1問に `"off": true` で外せます。

**止まる時**: 鍵が通らない(401)・支払いや前払いの残りが無い(402)・権利が無い(403)・回数の枠を越えた(429)の時は、残りを聞かずに止まり、欄に一言だけ出します。1回・1日の上限に届いた時も同じです。記録は `data/ai/<版>/`(撮った絵と `result.json`)に残ります。

**弱い所**: Decision は場所を返さないので、「この向きのどこか」までしか指せません。こわれが大きい絵では、ほかの問いまで「はい」に引っぱられる事があります。細い髪の毛の飛び出しのような小さい物は拾いにくいです。見落としも誤りもあります。

## ライセンス

MIT(作者 kageyama-ai)。同梱している three.js r181 も MIT です。出どころは [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) にあります。

---

## English

# miru3D 0.2.0

> **Human judgment, and a third eye.**
> An AI that builds something tends to go easy on its own work, so miru3D keeps the eyes separate. You decide what is cute and what is off. Before you look, an AI that did not build the model takes a first pass and picks up what is broken.

Turn your Blender character in the browser, click the spot that bothers you, and hand that mark to an AI as-is.

A sibling of kikitoru ("to hear") and omoidasu ("to remember"): this one is "to look".

When you ask an AI to fix a 3D avatar, most of the time is lost on *where*. "The outer corner of the right eye, where it lifts a little when closed" means nothing to an AI that does not know which object or vertex you mean. In miru3D you click that spot, and you get one JSON with the object name, vertex index, coordinates, view angle, blink value, your comment and a screenshot. Paste it into Claude Code or Codex and the AI can point at the same place inside Blender.

> **This is the very first version.** It has only been used in earnest on one model on the author's machine. If something does not work or is hard to understand, please tell me in an [Issue](https://github.com/kageyama-ai/miru3d/issues).

![Turning a head, closing the eyes and dropping marks in miru3D](docs/images/demo.gif)

![The miru3D screen: a head turned 30 degrees with three marks on it](docs/images/screen.png)

*Turn it, click, leave a word. Marks line up on the right; "Copy for AI" hands one to your AI. (The screen has an English switch; this shot is in Japanese.)*

### What it does

- **Watches and exports**: every time a `.blend` in a watched folder (or a single watched file) is saved, Blender runs in the background, exports it and the browser shows it. The `.blend` is opened read-only and never saved
- **Look around**: front, left/right 30/45/90°, from below; perspective or orthographic; hide hair; clay mode (shape only); background colour
- **Blink**: drives a blink shape key (`Blink` etc., configurable) from 0 to 1. Rigs where eyes or lashes follow the blink key through drivers mostly work too
- **Compare**: put the previous version, or any version, side by side at the same angle
- **Marks**: click the model, type a comment, save. One line in `data/marks.jsonl`, plus a screenshot in `data/marks/`
- **Hand to an AI**: each mark has "Copy for AI" (instruction + JSON + screenshot path). Or `python cli.py marks`
- **"Please look here"**: an AI (or a person) writes `cli.py look-add`; it appears on the right, and one click opens that version, angle and blink value
- **Running tasks**: a working AI can post what it is doing with `cli.py task-start` etc.
- **Reference overlay** (optional): overlay front/side reference pictures in the same frame
- UI in Japanese and English (button at the top right, or `?lang=en`)

### Requirements

- Blender (tested with 5.3). Found automatically; otherwise set `blender` in the config
- Python 3.10+ (standard library only)
- A browser with WebGL. The author uses the built-in browser pane of the Claude desktop app, so the model sits next to the conversation with the AI. Chrome, Edge etc. work too

Only tested on Windows 11 (macOS and Linux are untested).

### Install (let Claude Code do it)

Paste this into Claude Code:

```
Clone https://github.com/kageyama-ai/miru3d, build the sample .blend and start miru3D as in the README "Run" section.
Then open http://127.0.0.1:5899/ in a browser and check that the sample head appears.
After that, copy config.example.json to config.json and add my .blend to "watch" (ask me for the path).
```

### Run

```bash
git clone https://github.com/kageyama-ai/miru3d
cd miru3d
blender -b --factory-startup --python examples/make_sample.py -- examples/sample/suzanne_blink.blend
python server.py
```

Open `http://127.0.0.1:5899/`. The sample head appears in a few seconds. Click the face to add a mark; move the blink slider to close the eyes.

For your own file: `cp config.example.json config.json` and add your folder or file to `watch` (reloaded every 3 seconds), or just run `python server.py --watch path/to/head.blend`.

### Using the screen

| Want to | Do |
| :- | :- |
| Rotate | drag with the left button (or just drag with a pen) |
| Zoom | mouse wheel. **It zooms toward the pointer**, so wheel over the eye corner to get close to the eye corner |
| Pan | drag with the right button |
| Fixed angles | Front, L 30/45/90, R 30/45/90, Below |
| Touch | one finger rotates, two fingers zoom and pan |

The bottom-left shows the current yaw/pitch and the visible height in cm; marks store the same numbers.

- **Ortho**: no perspective. Use it to compare sizes with a reference picture or left against right
- **Hair**: hide/show hair (decided by name, `hair_re`) to see the forehead, ears and nape
- **Clay**: drop the textures and show grey shape only. Bumps, steps and creases hidden by colour show up in the shading
- **Blink**: slider from 0 (open) to 1 (closed); stop anywhere to check half-closed shapes
- **Version / Follow latest**: pick a version, or let the newest export replace it automatically
- **Compare**: the other version on the left, the current one on the right; rotation, zoom and blink move both together
- **Marking**: while on, a short click on the model drops a yellow "?". Type a comment and press Save (Enter), or Cancel (Esc). Turn it off if you only want to rotate. Marks appear in the list on the right: "View from here" returns to that view, "Copy for AI" to hand it over, "Delete" to remove it. "marks of other versions" shows earlier marks on the current version, so you can check the same spot after a fix. Transparent cut-out areas are clicked through
- **Save image**: saves the current view to `data/marks/` without a mark
- **Overlay**: appears when reference pictures are configured; overlays the picture closest to the current angle in the same frame, with an opacity slider. Use Front + Ortho for a clean outline comparison

In the Claude desktop app the author keeps miru3D open in the built-in browser pane next to the conversation: drop a mark, say "I marked it", and the AI reads `data/marks.jsonl` and the screenshot.

### One mark

See the JSON above. `part` = Blender object name, `vertex` = index of the hit triangle's corner closest to the click (same numbering as Edit Mode; on coarse meshes it can be a little off the click, the exact spot is `point_blender`), `point_blender` = world position in metres, `normal_blender` = face normal, `view.az` = yaw (0 = front, + = toward the model's left, Blender +X), `view.el` = pitch, `blink` = 0 open .. 1 closed, `image` = screenshot.

### Handing marks to an AI

Press "Copy for AI" and paste into your prompt, then add one line saying what to change. The screenshot path is included, so an AI that can open images will look at the same view first. For several marks: `python cli.py marks --last 3`.

### "Please look here" and running tasks

```bash
python cli.py look-add "suzanne_blink" "Is the gap gone at blink 1?" --az 20 --el 5 --blink 1 --size-cm 8 --compare "1219_193437" --focus Eye_L
python cli.py look-done <id|all>
id=$(python cli.py task-start "Codex" "Fix the eyelid" "No gap at blink 1")
python cli.py task-update $id "editing the shape key"
python cli.py task-end $id "Done, please check the new version"
```

Add "when you are done, post what I should look at with `python cli.py look-add ...`" to your prompt, and the answer arrives on screen.

### AI check (optional, new in 0.2.0)

A second opinion from an AI that did not make the model. It renders the shown version from a few angles chosen from the model's size (whole model front / three-quarter / sides / back / below, plus face close-ups when a face group exists, otherwise closer views of the middle), asks Gemini Decision 2 one request per picture with yes/no questions, and lists only the angles where something looks broken, with a thumbnail. Click "View from here" to turn the model to that angle. You still make the call; the AI only points.

1. Create a Gemini API key in Google AI Studio and put it in the `GEMINI_API_KEY` environment variable (not in the config file; miru3D never writes the key to disk, logs or the browser). Windows: `setx GEMINI_API_KEY "<key>"`, then start `python server.py` from a new terminal. macOS/Linux: `export GEMINI_API_KEY="<key>"`.
2. The log says `ai check on` and an "AI check" panel appears on the right. Press "Show it to the AI".
3. No key (or `"ai": {"enabled": false}`) means no panel and nothing is sent; everything else works as before.

> **Before you send your own character**: on the free tier of the Gemini API, what you send is used to improve Google's products (see "Used to improve our products" on Google's official pricing page). Use a paid tier, or do not use this panel, for characters you do not want to share. Only the rendered pictures and the question text are sent, never the `.blend` or the mesh.

Settings live under `"ai"` in `config.json`: `enabled` (true), `key_env` (`GEMINI_API_KEY`), `model` (`gemini-decision-2`), `auto` (false; when true, versions are sent automatically), `max_calls_per_check` (8), `max_calls_per_day` (40, counted in `data/ai/usage.json`), `threshold` (0.6), `image_size` (768), `context` (extra sentence before each question), `questions` (replaces the defaults; see `DEFAULT_QUESTIONS` in `ai_check.py` and the example in the Japanese section; `tags` limits a question to some views, `"off": true` disables one). The default questions cover holes/tears, inside-out faces, z-fighting, stray spikes, texture stretch/seams, floating or pasted-on parts, black stains, and left/right mismatch (front views only).

On HTTP 401, 402, 403 or 429, and at the per-check or daily limit, miru3D stops without asking the rest and shows one line in the panel. Results are kept in `data/ai/<version>/`.

Limits: Decision returns no location, so miru3D can only say "somewhere in this view". A badly broken picture can pull other questions to "yes" too. Tiny problems such as a few stray hair strands are easy to miss. It misses things and it is sometimes wrong.

### Settings

See the table in the Japanese section; the keys are the same. In short: `watch` (folders/files), `blender`, `port`, `data_dir`, and under `export`: `include_re`/`exclude_re`, `face_re`/`eye_re`/`hair_re` (grouping by object and material names), `blink_shape_keys`, `blink_samples`, `disable_modifier_types` (default `SUBSURF`, `MULTIRES`, so vertex numbers match your mesh), `bake_vertex_colors` (bake node-only colours into vertex colours, off by default). Optional `references` + `reference_frame` for the overlay.

### Known limits

- Tested only on Windows 11, Blender 5.3 and the Claude desktop app's built-in browser (Chromium-based)
- **Vertex numbers**: modifiers that change the vertex count are switched off before export. If another modifier (e.g. Mirror) still changes it, numbers refer to the evaluated mesh and the mark says `vertex_is_original: false`
- **Colours are approximate**: miru3D follows the node tree to one base-colour image. No lighting, shading or toon effects (flat unlit colour). Node-only materials are grey unless baked
- Transparency is alpha cut-out only; no proper blending
- **Front is Blender's -Y side.** Models facing +Y show their back on "Front"
- Hair/eye grouping is by name patterns only
- Blink drivers: a driver that follows another blink key is kept; any other driver on a blink key is muted and the value is set directly
- Very large meshes are slow; performance is not measured
- The server listens on `127.0.0.1` only. The only thing sent out is the AI check (rendered pictures and question text), and only when a key is set and you use it
- "Delete" moves the mark to `data/marks/deleted/` and `data/marks_deleted.jsonl`

### License

MIT (kageyama-ai). The bundled three.js r181 is MIT as well; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
