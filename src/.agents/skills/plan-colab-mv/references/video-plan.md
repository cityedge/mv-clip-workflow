# Colab向け機械処理用JSON

完成時は人間向けMarkdownと別に `mv-video-plan.json` を必ず出力する。
[JSON Schema](video-plan.schema.json)と、[動画人物参照あり](video-plan.reference.example.json)または[なし](video-plan.example.json)の見本を使う。見本のカット数や曲尺は企画の推奨値ではない。

ルートの必須項目：

|項目|意味|
|---|---|
|format|動画人物参照を使う企画は `mv-video-plan/2`。参照なしの新規企画は従来の `mv-video-plan/1`。既存の /2 を編集するときは版を維持|
|project_id|作品に一度割り当てる英数字・ハイフン・下線のID。新規は `mv-`＋UUIDなど。作品名変更や企画更新でも維持|
|title|表示用MV名。フォルダー名は整理アプリで調整できる|
|shape|`landscape` / `portrait` / `square`|
|song_duration|曲全体の秒数。有限の数値|
|audio_id|曲音源の素材ID。音源を一切使わない企画だけnull|
|assets|動画生成に必要な開始画像・終了画像・音源と、動画に割り当てた人物参照。静止画作りにだけ使う参照は含めない|
|cuts|本編を時刻順に記載し、その後に配置自由のカットイン|

assetsの各要素は `id`, `kind`（image/audio、/2 では reference も可）, `filename` を必須とする。
画像IDはMarkdownの画像一覧と同じ。流用は同じIDを参照し、同じファイルを複製しない。
新規出力は各素材に `filename_hint` も記入する。旧JSONでは省略されているため、そのまま検査・整理できる。

|分かっていること|filename|filename_hint|
|---|---|---|
|利用者が元名を指定、またはローカル一覧で確認した|元名をそのまま（例 `曲(1).wav`）|null|
|これから生成して保存する画像|Markdownと同じ推奨保存名（例 `C001_start.png`）|null|
|チャットの添付表示名だけが分かる|null|表示名をそのまま（例 `曲 (1).wav`）|
|名前が分からない、または表示名をその素材の照合に使えない|null|null|

元名・候補とも、素材種類に合う拡張子を含む安全なファイル名だけを使う。配信用の形式違い・仮パスは候補に使わない。連番や拡張子を推測で書き換えない。歌詞・SRT・準備専用の参照はMarkdownだけで管理する。

cutsの各要素の必須項目：

|項目|値|
|---|---|
|id|`C001`、`KI01`などの一意ID。更新時も同じカットのIDは維持|
|kind|本編main、配置自由cutin|
|section / label|セクション名と短い説明。カットインのsectionは空文字列|
|mode|i2v / flf2v|
|start_image / end_image|素材ID。i2vのend_imageはnull。flf2vは両方必須|
|reference_image|/2 の全カットで必須。人物参照の素材IDを1つ、使わないカットは明示的にnull。/1 はキー自体を書かない|
|audio_mode|file / none。間奏も曲音源を使う場合はfile。歌唱指示とは別|
|start / end|本編は曲頭基準の秒数。cutinは両方null|
|seconds|1～30秒の数値。本編はend−start。cutinは通常2～3秒|
|prompt|LTX 2.5と2.3に共通の英語全文。Markdownの動画プロンプトと同一|

本編は0秒からsong_durationまで連続して覆い、余裕・重複を作らない。端数は小数秒を保持する。
カットインの尺は本編の合計に加えず、音源なしとする。JSON内にコメント、末尾カンマ、NaN、説明用ラベルを入れない。
人物名・ID・素材名はプロンプト本文に持ち込まない従来ルールをJSONにも適用する。

## 動画人物参照

- I2V・FLF2Vのどちらでも、本編・カットインごとに判断する。例として歌唱の C002 と C004 に同じ `"reference_image": "REF01"`、風景の C003 には `"reference_image": null` を記す。前カットから引き継がない。
- REF01 を `{"id":"REF01","kind":"reference","filename":"REF01_front.png","filename_hint":null}` のように1度だけ登録する。既存画像の元名が不明なら上の表に従う。開始・終了は kind=image のまま。参照IDに開始・終了や音源のID、パス、配列、未使用の衣装資料を使わない。
- 動画用と静止画用に同じ顔写真を兼用できる。別人なら別ID・別ファイル。人物名・参照ID・`pic1`・強度・モデル指定は英文に書かない。企画は人物とカットの対応を保持し、エンジンに応じた処理は実行時に行う。

## 後工程

引き渡し前に[検査スクリプト](../scripts/validate_video_plan.py)を最終ファイルに対して実行する。定義外のキーや重複キー、素材IDの参照先と種類、本編の先頭・隣接境界・曲末、各カットの実尺も検査する。平均10・8・6秒でも「字幕に合わせる」でも、実尺は確定した開始・終了時刻の差を記す。方式や字幕番号、作業用のミリ秒欄は企画JSONに加えない。

画像生成スキルはこのJSONを一緒に引き継ぐ。採用画像を実ファイルとして納品するときは、その素材のfilenameを納品名に、filename_hintをnullにする。企画の時刻やプロンプトを変更しない。
動画人物参照は完成ZIPの `references/` 直下へ実ファイルを同梱し、同じZIP内の更新済みJSONを使う。音源は利用者が用意する。
`project.json` はPrepが作成する。企画スキルは作成しない。/2 には対応版のPrepが必要。旧版 v0.7.0 は /1 専用。
利用者は作品サブフォルダー全体をDriveの `マイドライブ/LTX25_Colab/` にアップロードする。
GPU版11 alpha.20以降は `mv-colab-project/2` からカットに指定された人物参照の配置先を読み込む。個別変更はノートブックで行う。
