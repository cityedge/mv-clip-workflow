# MV Clip Workflow 技術ノート

対象はパッケージ **v0.7.0**、同梱プラグイン **v0.7.0**、LTX生成フォーム **v1.0.20**。例には配布物の24秒のサンプル作品「雨の街」を使います。[企画JSONの完全な例](docs/mv-video-plan.example.json) · [変更履歴](CHANGELOG.md)

## どこで何を処理するか

| 実行場所 | 入力 | 処理と出力 |
|---|---|---|
| チャットの企画・字幕スキル | セクション付き歌詞、歌詞SRT、正確な曲尺、必要に応じて参照画像 | コンテと画像指示を `mv-production-plan.md`、カットの時刻・素材ID・英語プロンプトを `mv-video-plan.json` に保存。企画JSONを検査し、リリックモーション用の `jizura.srt` も渡す。 |
| 画像生成スキル、または外部の画像生成サービス | 指示書の日本語プロンプトと参照画像 | カットの開始画像と、FLF2Vで使う終了画像を制作。画像生成スキルの累積ZIPには画像・状態・企画ファイルが入り、途中再開に使える。 |
| ブラウザのMV Clip Prep | ローカルの親プロジェクトフォルダー | File System Access APIで、利用者が選んだディレクトリ配下を検索。企画の素材IDと実ファイルを対応付け、アップロード用の作品フォルダーを作る。Driveへのアップロードは利用者が行う。 |
| Colab CPU | モデルマニフェスト、Google Drive | 初回にモデルをDriveの共通フォルダーへ配置して検査。作品を追加したときも同じモデルを使える。 |
| Colab GPU | 作品の `project.json`、配置済み画像・音源、共通モデル | 選択カットをフォームへ適用。生成ボタンで素材を前処理し、ComfyUIで開いた版のLTX-2.3または2.5を実行。テイクをMP4としてDriveへ戻す。 |
| 編集 | 採用したMP4と元のフル音源 | MV Clip Studio Webで本編とカットインを配置。歌詞のリリックモーションには、企画時に保存した字幕をJIZURAで開く。 |

## ファイル配置

**1. ローカルでPrepに開かせるのは親プロジェクトです。** 素材は直下にもサブフォルダーにも置けます。以下は画像ZIPを展開した場合の一例です。

```text
雨の街プロジェクト/
  song.wav
  mv-production-plan.md
  jizura.srt
  生成画像/
    mv-video-plan.json
    images/
      C001_start.png
      C002_start.png
      C002_end.png
      KI01_start.png
```

**2. Prepで整理したら、親直下にできた「雨の街」フォルダー全体をDriveへアップロードします。** GPU版は `LTX25_Colab` の直下で、直下に `project.json` を持つ作品を探します。フォルダーをもう一段包むと一覧に現れません。

```text
マイドライブ/LTX25_Colab/
  models/                         CPU版が準備。全作品で共有
    diffusion_models/
    text_encoders/
    vae/
    latent_upscale_models/
  雨の街/                         Prepが作った作品フォルダー
    project.json                  配置済み素材とカット設定
    move-journal.json             Prepがローカルでの移動を再開するための記録
    audio/song.wav
    images/C001_start.png
    images/C002_start.png
    images/C002_end.png
    images/KI01_start.png
    renders/C001_T01_LTX25_song_000_000-012_000.mp4
    progress/C001.json            生成の進捗・保存済みテイクへのパス
    progress/C001.draft.json      フォームの下書き
    progress/engine.default.json  05で変更した作品の標準エンジン
    progress/method.default.json  作品の標準生成方式
  output/                         下段の通常生成。ジョブごとに保存
```

`renders/` と `progress/` のファイルはGPU版の操作時に作られます。Markdown・元歌詞・SRT・人物参照専用の画像はローカルで保管できます。GPU版が参照する生成素材は `project.json` の `assets` で決まります。

## 企画JSONから配置済みJSONまで

| 項目 | 規則 |
|---|---|
| 形式 | 企画スキルの出力は `mv-video-plan.json`（`format: "mv-video-plan/1"`）。Prepの出力は `project.json`（`format: "mv-colab-project/1"`）。どちらもUTF-8のJSON。読み込み上限は2 MiB、素材・カットはそれぞれ最大1,000件。 |
| 作品 | `project_id` は企画更新時も維持する識別子。`title` は表示名。`shape` は `landscape`、`portrait`、`square`。`song_duration` は曲全体の秒数。`audio_id` は共通音源の素材IDで、全編音源なしなら `null`。 |
| 素材 | `assets[]` の `id` は素材内で一意。`kind` は `image` または `audio`。対応形式は画像がPNG/JPEG/WebP、音源がWAV/MP3/FLAC/M4A/OGG。`filename` と `filename_hint` は拡張子を含むファイル名。ディレクトリの指定は配置後の `path` が担う。 |
| カット | `cuts[]` に一意な `id`、`kind`、`section`、`label`、`mode`、`start_image`、`end_image`、`audio_mode`、`start`、`end`、`seconds`、`prompt` を記載。`prompt` は英語の動画指示。I2Vは開始画像IDと終了側 `null`、FLF2Vは両方の画像IDを持つ。複数カットから同じ素材IDを参照できる。 |
| 時刻 | `main` は曲頭基準の秒数で、0から曲末まで連続し、`seconds = end − start`。企画JSONでは本編の後に `cutin` を並べる。カットインは `start` と `end` が `null`、`audio_mode: "none"` で尺だけを持つ。各カットは1〜30秒。本編の間奏でも曲音源を使うなら `audio_mode: "file"`。 |
| 配置情報 | Prepが各素材に作品フォルダー相対の `path` と実サイズ `bytes` を追加。例は `"path": "images/C002_end.png"`。未配置の素材は両方 `null`。GPU版は開始画像・必要な終了画像・使用音源のパスとバイト数が合うカットを「準備済み」にする。 |

たとえば「雨の街」の `C002` を適用すると、`C002_START` と `C002_END` を各画像の `path` に解決し、`SONG` の12秒から24秒を使ってFLF2Vを生成します。`KI01` は画像1枚と3秒の尺だけで生成し、編集時に挿入位置を決めます。

スキルは保存した企画JSONにスキーマ検査とID・タイムラインの照合を実行します。開発者が再検査する場合は、Pythonと `jsonschema>=4.18` を用意し、リポジトリ直下で次を実行できます。[JSON Schema](src/.agents/skills/plan-colab-mv/references/video-plan.schema.json) · [ファイル名と各フィールドの詳細](src/.agents/skills/plan-colab-mv/references/video-plan.md)

```shell
python -X utf8 src/.agents/skills/plan-colab-mv/scripts/validate_video_plan.py docs/mv-video-plan.example.json
```

## Prepがファイルを選び、移動する手順

1. 親フォルダー配下を再帰検索します。ドットで始まる項目と整理済み作品フォルダーは探索から外します。企画JSONが複数あってバイト単位で同一なら直下を優先し、内容が異なる場合は相対パスで選びます。
2. ローカル名が確定していれば `filename` を使います。添付時の表示名だけが判明していれば `filename: null` と `filename_hint` を使います。たとえば `song (1).wav` が添付表示名なら、番号あり・なしの両方を候補にできます。旧JSONの連番付き名称も照合できます。複数候補は直下を優先し、連番付きの候補がすべてサブフォルダーにある場合は手動選択です。
3. 選ばれた実ファイルを `audio/` または `images/` へコピーし、1 MiBずつ内容を照合します。途中経過を `move-journal.json` に記録し、配置済みJSONを書いた後、元ファイルをもう一度照合して削除します。中断時は同じ親・作品フォルダーで再開できます。無関係な同名フォルダーへの書き込みは拒否します。[検索・照合・移動の実装](src/mv_clip_prep/files.js)

## CPUとGPUの処理

2.5版は01（CPU）と02（GPU）、2.3版は03（CPU）と04（GPU）を組で使います。2.3用の `_LTX23.ipynb` は [専用の6ファイル](src/tools/ltx25_mv_colab/manifest23.json) を使い、[Stick9190のGemma 3 12B IT INT8 ConvRot](https://huggingface.co/Stick9190/gemma-3-12b-it-int8-convrot) と専用のBF16投影を `DualCLIPLoader` で読み込みます。自動取得はリビジョンを固定し、CPUで新規取得分のSHA-256を確認します。配置済みはサイズで再利用します。2.5は従来の `CLIPLoader` を使います。どちらも `LTX25_Colab/models/` を参照します。

- **CPU版**　Driveにモデル用ディレクトリを作り、利用条件の確認後にモデルを取得します。2.5の対象はTransformer、テキストエンコーダ、映像VAE、音声VAE、空間アップスケーラの5ファイル。手動配置も可能です。④でファイルの配置を確認し、Driveへの保存を確定してからCPUランタイムを終了します。正確なファイル名・保存先・バイト数・取得元リビジョンはマニフェストにあります。[モデルマニフェスト](src/tools/ltx25_colab/manifest.json)
- **GPU版**　①でDriveを接続し、Colabランタイム内で専用のComfyUIを起動します。②のフォームは選択カットの画像パス・音源パス・時刻をそのエンジンに渡します。フル音源をUIにアップロードし直す手順は不要です。企画選択のたびに全画像や音源をRAMへ展開する処理はありません。[MVフォームとカット読込](src/tools/ltx25_mv_colab/mv_runtime.py) · [エンジンの初期化・実行](src/tools/ltx25_colab/runtime.py)
- **生成**　画像を指定サイズへ合わせ、音源ありなら指定区間を切り出します。出力は24 fps、横896×512・縦512×896・正方形640×640。完成フレーム数を24 fpsに合わせ、内部生成用には必要な `8n+1` フレームに広げ、完成尺に切り戻します。標準の `8plus3` は第1パス8ステップ、空間拡大後の第2パス3ステップ。入力Seedが `-1` なら生成ごとに抽選し、第2パスのSeedは0です。`full8` は最終解像度で第1パスを実行し、FLF2V・LF2Vでガイドを除去して復号します。拡大と第2パスのノードは実行グラフから除外します。手動生成の `settings.json` は `method`、`steps`（`[8, 3]` または `[8]`）、`pass2_seed`（`0` または `null`）を記録します。音源なしは音声条件を外したグラフで無音MP4を作ります。[前処理とグラフ構築](src/tools/ltx25_colab/core.py) · [元のComfyUIグラフ](src/MV_Still_Studio/workflow_ltx_i2v.json)
- **方式とメモリ**　企画カットはI2VとFLF2Vに対応。手動フォームではT2Vと、終了画像だけのLF2Vも使えます。FLF2V/LF2Vの「参照画像の処理前にGPUメモリを確保」は参照画像のエンコード時に使う設定で、出力時のタイル復号とは独立しています。通常は最大12秒、長尺モードは最大30秒です。完成尺が12秒を超え、現在のエンジンで生成を試行済みなら、生成前にエンジンを再起動します。

### GPU版①の高速読み込み

02・04・05は `FAST_MODEL_LOADING` が標準でオンです。Drive接続後、同じアカウントでDrive APIを追加認証します。環境構築と並行して、開いた版の全モデルを1ファイルずつ2つの範囲に分けて取得します。作業先はランタイム内の `/content/ltx25_colab/model_cache/` です。モデル容量（単独版で約40～41 GB、05で約80.4 GB）に加えて環境・動画用に12 GiBを残します。重みのロードは初回生成時です。

一時的な通信障害では各範囲の未受信部分から最大2回再試行します。応答範囲、受信量、転送前後のDrive IDと版、サイズ、safetensorsのヘッダーとオフセットを確認し、一時ファイルを確定します。全量ハッシュ照合は行わないため、同サイズで構造に影響のない破損は検出できません。

認証・転送失敗や空き容量不足では、完了済みカテゴリを保持し、残りはマウントから読み込みます。映像・音声VAE、および2.3のテキストエンコーダーと投影ファイルは各組が揃ったときだけ一時ディスクを使います。Drive原本の欠損・サイズ異常や、直接参照するモデルのヘッダー異常は起動を停止します。オフでは追加認証を呼びません。①の再実行や同一ランタイムのエンジン再起動では再転送しません。高速読み込みの設定やノートブックを変えるときは保存を確定してランタイムを削除します。

### 05でのモデル切り替え

[併用版のソース](src/tools/ltx_mv_dual) は単独版の2つのマニフェストとワークフローを組み込みます。01と03で保存した11ファイルを同じDriveから参照します。高速読み込み先は一時ディスクです。推論用のComfyUIプロセスは1つで、両モデルを同時にGPUへ常駐させません。

作品の標準は `progress/engine.default.json` の作品IDと `engine`（初期値 `LTX25`）で管理します。カットの下書きの `values.engine` が `inherit` または未指定の場合は生成時の標準を使い、`LTX25` と `LTX23` は固定します。02・04は各版のモデルで実行し、同じカットの通常の下書き保存時には05の固定指定を引き継ぎます。「元の設定をロード」で個別指定を解除します。

カット選択時にはエンジンを切り替えません。次の生成が直前に使ったモデルと異なる場合は推論直前に子プロセスを再起動します。長尺の再起動と重なっても1回です。バッチは選択位置からカット順で、エンジン別に並べ替えません。別のノートブックと同じ作品を並行して生成すると、進捗やテイク番号が競合するおそれがあります。

## カットを開き直したときの値

| 操作 | 読み書きする内容 |
|---|---|
| このカットを適用 | 企画の方式、素材、時刻、プロンプトを読み、同じカットの下書きが有効なら編集値を復元します。画像・音源パスは配置情報から毎回解決します。 |
| カットを切り替える・解除する | 適用中カットのプロンプト・Seed・時刻などを `progress/<ID>.draft.json` に保存します。作品切替や一覧更新でも保存します。入力直後・生成ボタンを押した瞬間・ブラウザを閉じた時点は下書きの保存契機ではありません。 |
| 生成方式を変更する | 作品標準は `progress/method.default.json` に作品IDと保存し、初期値は `8plus3` です。下書きの `values.method_choice` は `inherit`、`8plus3`、`full8` のいずれかです。旧版の `values.method` は `full8` だけを個別指定として引き継ぎます。実行時の `method` は進捗と直近成功記録に残します。F8の出力例は `C001_T02_LTX23_F8_song_000_000-012_000.mp4` です。 |
| 元の設定をロード | 一覧で選んだカットの下書きをリセットして企画値を適用します。生成方式は作品の標準に従います。ほかの初期値はSeed `-1`、タイル復号オフ、FLF2VのGPUメモリ確保オン。長尺は企画尺が12秒を超えるとオンになります。 |
| 生成済みの判定 | `progress/<ID>.json` の直近成功記録と出力先の存在を確認します。作品ID・画面比率・カット定義・参照素材の配置情報から計算した指紋を照合します。これは設定情報のハッシュで、素材本体の内容ハッシュではありません。 |

通常適用で下書きにタイル復号の指定がない場合はフォームの現在値を使います。またI2V復元後に手動でFLF2Vへ変更すると、その方式で前に編集したプロンプトや非表示だったチェック状態が現れる場合があります。企画のFLF2Vカットを初期化するには、そのカットを選んで「元の設定をロード」を使います。

## 本編プレビューと連続生成

Prepは本編カットの開始・終了時刻を曲頭からの秒数として再生します。位置が未定のカットインは個別に確認します。FLF2Vのフェードはカット中央を中心に、1秒とカット尺の半分のうち短い方を使います。音源が未選択なら無音でシークできます。

GPUフォームのバッチは選択位置からリスト末尾へ進み、開始時点で準備済みのカットから最大5件・10件・全件を抽出します。既定では生成済みを除外します。「生成済みも再生成」は生成済みを含む新規テイクを作成し、作品変更時にオフに戻ります。既定では末尾で終了します。折り返しを有効にすると、選択位置より前のカットを後ろに連結してから準備状況と件数で絞り込み、各カットを一度だけ対象にします。選択中かつ適用中のカットはフォームの編集値を使い、後続カットは順次、通常の適用処理で下書きを復元します。各MP4の保存成功を確認してから次の1件を送ります。進行管理は開いているフォームが担当するため、処理中は接続とフォームを維持してください。

「このカットが終わったら停止」は保存後に終了します。通常の中止、生成エラー、Drive保存失敗でも後続の送信が止まります。保存失敗時は同じランタイムで「Drive保存を再試行」を実行し、再開したいカットを選び直します。完了済みの判定には作品の進捗記録を使います。

### GPUフォームでの生成済み動画の確認

「生成済みクリップをプレビュー」の展開・一覧更新時だけ、選択作品の `project.json` と `renders/` 直下を読みます。単体再生はカットインと未分類のMP4も対象です。連続再生は `cuts` の順に、本編ごとにファイル名の `_T数字_` が最大の1本を採用します。モデルと方式は混在できます。先頭のカットIDが一意に判別できないものは「その他」です。生成済み判定用の `progress/` は参照・変更しません。追加・削除後は動画一覧を更新してください。

プレビュー専用のワーカーがファイルを512 KiBずつ読み、ブラウザーで内容を照合して再生します。1本256 MiBまでで、再生中の1本と次の1本だけを対象にします。連結ファイルや音源の再合成は行いません。閉じるか作品を変えると再生を止めてURLを解放します。

生成操作とステータス取得はプレビューの完了を待ちません。バッチ中は先読みを止め、再生に必要な転送だけを行います。準備・再起動・保存中は新規の読み込みを待機させます。送信済みの読み込みは完了する場合があります。再生エラーはプレビュー欄に表示し、生成キューや保存結果を変更しません。

単体再生で一覧を取得すると、更新日時（マウント先のファイルの `st_mtime_ns`）が最新のMP4を選択します。同時刻ならファイル名の辞書順で最後のものを選びます。連続再生中は次の動画を受信するまで前の動画の最終フレームを残し、受信後に再生ソースを切り替えます。

「読み込みを中止」「一覧取得を中止」は対象のプレビュー要求だけを取り消します。ブラウザーは応答待ちと以後の転送を打ち切り、遅れて届いた結果を破棄します。Drive側で実行中の1回の読み込みは完了まで待つ場合があり、その間に次の再生を選ぶと読み込み開始まで時間がかかることがあります。動画生成の中止やバッチの停止予約には影響しません。

### GPUフォームの計測表

工程ごとの時間は入力準備からローカルMP4の完成までを集計し、各工程の秒数を足して合計時間を表示します。画面の「所要時間」はその後の保存処理も含みます。「現在」はGPU全体とシステムRAMの直近の測定値です。生成中は工程別の最大値と同じサンプルを使います。計測器が動いていない間は表を展開しているときだけ、状態取得に合わせて別スレッドで測定します。6秒以上更新されていない値は表示しません。保存される工程別の計測結果には「現在」の行は含めません。

## 出力と再試行

| ボタン | 保存先 | 使い道 |
|---|---|---|
| 上段「MVクリップを生成」 | `作品/renders/<カットID>_T01_<LTX23またはLTX25>_<名前>.mp4` | 編集用の動画。再生成すると `T02` 以降になります。本編の自動命名では末尾に音源の開始・終了時刻が付きます。 |
| 下段「動画を生成」 | `LTX25_Colab/output/<ジョブ名>/` | 手動生成や設定確認。MP4、実際のSeedを含む `settings.json`、`workflow.api.json`、`performance.json`、ログ、使用素材、ZIPを保存します。 |

テイク番号は同じカットの既存MP4の最大番号に1を足します。旧版のモデル名なしも数えます。`progress/<ID>.json` の `model` は直近の試行、`last_success.model` は直近の成功分です。旧記録はモデル名がなくても有効です。下段のMP4名と `settings.json` の `model` にも同じ識別子を使います。モデルは指紋に含めず、バッチの生成済み判定と下書きを共用します。Drive上の競合を避けるため、同一作品は同時に生成しないでください。

「作品」に出ない場合はDrive上の階層と `project.json` の位置を確認します。特定のカットだけ「素材不足」なら、そのカットのIDから `assets[].path` を引き、ファイルの存在と `bytes` を確認してください。生成成功後にDrive保存だけ失敗した場合は、ランタイムを維持したまま「Drive保存を再試行」を使うと、そのテイクの保存を続行できます。

## ソースと配布物

公開サイトは `docs/`。ブラウザアプリのソースは [mv_clip_prep](src/mv_clip_prep)、ノートブックの共通生成処理は [ltx25_colab](src/tools/ltx25_colab)、MV専用のフォーム・保存処理は [ltx25_mv_colab](src/tools/ltx25_mv_colab) にあります。公開ノートブックはPython・フォーム・グラフを埋め込んだ生成物です。再ビルドはリポジトリ直下で次を実行します。[ビルダー](src/tools/ltx25_mv_colab/build.py) · [開発環境と公開方法](README.md)

```shell
python -B src/tools/ltx25_mv_colab/build.py --refresh-pages
```

## English quick reference

GPU cell ① stages all models by default using two Drive API ranges per file during setup. Use CPU 01 and 03 for dual GPU notebook 05. Engine overrides are independent of method choices. Changing engines restarts the worker before generation, preserving cut order. Leave ~40–41 GB for one model set or ~80.4 GB for both plus 12 GiB for work files. If authorization, transfer or validation fails, complete groups stay local and remaining groups use mounted Drive. Size and structural checks do not verify every byte. Disable fast loading to use Drive directly. Start a fresh runtime to change modes.

Open the local parent project in Prep. It locates the plan and media recursively and creates a child folder containing `project.json`, `audio/` and `images/`. Upload **that child folder** directly into `My Drive/LTX25_Colab/`. The CPU notebook prepares the shared models. The GPU notebook reads the prepared project, resolves the selected cut’s media by relative path and size, and submits one generation job when requested. Use the upper button for numbered MP4 takes under the project’s `renders/`, or the lower button for a full diagnostic package under the shared `output/`. The editable draft and last successful take are recorded separately under `progress/`.
