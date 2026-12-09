# Colab向け機械処理用JSON v1

完成時は人間向けMarkdownと別に `mv-video-plan.json` を必ず出力する。
[JSON Schema](video-plan.schema.json)と[小さな形式見本](video-plan.example.json)を使う。見本のカット数や曲尺は企画の推奨値ではない。

ルートの必須項目：

|項目|意味|
|---|---|
|format|固定文字列 `mv-video-plan/1`|
|project_id|作品に一度割り当てる英数字・ハイフン・下線のID。新規は `mv-`＋UUIDなど。作品名変更や企画更新でも維持|
|title|表示用MV名。フォルダー名は整理アプリで調整できる|
|shape|`landscape` / `portrait` / `square`|
|song_duration|曲全体の秒数。有限の数値|
|audio_id|曲音源の素材ID。音源を一切使わない企画だけnull|
|assets|動画生成に必要な開始画像・終了画像・音源のみ。参照準備専用画像は含めない|
|cuts|本編を時刻順に記載し、その後に配置自由のカットイン|

assetsの各要素は `id`, `kind`（image/audio）, `filename` を必須とする。
画像IDはMarkdownの画像一覧と同じ。流用は同じIDを参照し、同じファイルを複製しない。
既存ファイル名は確認した元の名前・拡張子を維持する。チャット配信画像のwebp名を元のpng名に置き換えない。
未生成画像はMarkdownの推奨保存名を記入する（例 `C001_start.png`）。未確認の既存ファイル名はnullとし、アプリで選択する。架空名を実在する名前として書かない。
ファイル名はパスではなく末尾の名前だけ。絶対パスやDriveパスは企画JSONに書かない。

cutsの各要素の必須項目：

|項目|値|
|---|---|
|id|`C001`、`KI01`などの一意ID。更新時も同じカットのIDは維持|
|kind|本編main、配置自由cutin|
|section / label|セクション名と短い説明。カットインのsectionは空文字列|
|mode|i2v / flf2v|
|start_image / end_image|素材ID。i2vのend_imageはnull。flf2vは両方必須|
|audio_mode|file / none。間奏も曲音源を使う場合はfile。歌唱指示とは別|
|start / end|本編は曲頭基準の秒数。cutinは両方null|
|seconds|1～30秒の数値。本編はend−start。cutinは通常2～3秒|
|prompt|LTX 2.5へ送る英語全文。Markdownの動画プロンプトと同一|

本編は0秒からsong_durationまで連続して覆い、余裕・重複を作らない。端数は小数秒を保持する。
カットインの尺は本編の合計に加えず、音源なしとする。JSON内にコメント、末尾カンマ、NaN、説明用ラベルを入れない。
人物名・ID・素材名はプロンプト本文に持ち込まない従来ルールをJSONにも適用する。

## 後工程

引き渡し前に[検査スクリプト](../scripts/validate_video_plan.py)を最終ファイルに対して実行する。定義外のキーや重複キー、素材IDの参照先と種類、本編の先頭・隣接境界・曲末、各カットの実尺も検査する。基準尺の10・8・6秒は演出の目安であり、実尺は確定した開始・終了時刻の差を記す。

画像生成スキルはこのJSONを一緒に引き継ぐ。採用画像の保存名が変わったときだけ、その素材のfilenameを確認済みの実名に更新する。企画の時刻やプロンプトを変更しない。
ローカルアプリMV Clip Prepは親プロジェクト直下のJSONと素材を照合し、作品サブフォルダー内へ移動する。
配置後は別形式 `mv-colab-project/1` の `project.json` をアプリが作る。各素材に相対 `path` と `bytes` を付け、不足素材は両方nullにする。企画スキルはこの配置済みJSONを捏造しない。
利用者は作品サブフォルダー全体をDriveの `マイドライブ/LTX25_Colab/` にアップロードする。
専用ノートブックはproject.jsonだけを読み、素材の揃ったカットを既存フォームへ適用する。生成ボタンは利用者が押す。
