# MV Clip 11 Local

Windows、NVIDIA GPU、同じPCで起動するComfyUIを対象にしたColab 11のローカル版です。MV Still StudioやGoogle Driveは不要です。通常起動と環境チェックではインストールやモデル取得を行いません。モデルの配布元・配置先は [MODEL_LIST.md](MODEL_LIST.md) を参照してください。English instructions follow below.

## 初回セットアップ

### 1. アプリ用Python

書き込み可能なフォルダーに展開し、起動用CMDのある場所でPowerShellを開きます。すでにPythonがある場合はその環境を使えます。新しい仮想環境を作りたい場合は下の「新規環境の例」に進んでください。

#### 既存のPythonに不足分だけ追加する

1. 起動用CMDは環境変数 `LTX_LOCAL_PYTHON`、アプリ直下の `.venv`、`python_path.txt` の順にPythonを探します。既存の環境を指定するには、起動用CMDの隣に `python_path.txt` を作り、目的の `python.exe` の絶対パスを引用符なしで1行、UTF-8（BOMなし）で保存します。環境変数がある場合はそちらが優先されます。
2. 基本機能だけなら次のコマンドを実行します。起動用CMDが選んだPythonと追加候補を確認し、追加する場合だけ `y` を入力します。Enterで中止できます。既存パッケージの置き換えが必要な場合は停止します。

   ```powershell
   .\Start_MV_Clip_11_Local.cmd --setup
   ```

3. 必要な機能に応じて下表のオプションを選べます。どのオプションでも基本の2パッケージを確認します。`--setup all` は両方の追加機能を含みます。
4. 完了後はGeneratorを再起動し、「環境チェック」で使用する機能を確認します。「アプリ・FFmpeg」→「Python」が実際の起動先です。モデルやFFmpegは別途用意します。

| 機能 | 起動用CMDの引数 | 不足時に追加するもの | 先に用意するもの |
|---|---|---|---|
| 通常生成・プレビュー・人物参照・顔補修 | `--setup` | Pillow 10以上、websocket-client 1.8以上 | Pythonとpip（`--dry-run --report` 対応） |
| ボーカル分離（CPU） | `--setup vocals` | Demucs 4.0.1、NumPy、Juliusと依存パッケージ | 対応するtorchとtorchaudio |
| アップスケール（GPU） | `--setup upscale` | NumPy | CUDA対応のtorch |

**共有環境の注意**　PyTorch一式を自動で変更しません。既存のtorchに合わせてtorchaudioを選んでください。すでに互換性のない版が入っている場合や、別アプリと条件が合わない場合は専用環境を推奨します。`local-paths.json` に `demucs_packages` や `upscale_packages` を指定している機能は追加対象から外れるので、参照先を確認してください。

Tkはフォルダーダイアログ用の任意機能です。使えない場合はパスを入力します。通常の人物参照・顔補修のOpenCVはComfyUI側で使います。旧ノード構成で `MVStudioFaceIDCrop` を使わずアプリ側で顔を切り抜く場合だけ、アプリ側にもOpenCV・NumPyとYuNetが必要です。

#### 新規環境の例

以下はPython 3.10（64ビット）とCUDA 12.8対応環境の例です。最初の2行で基本機能を準備できます。後半2行はアップスケールとボーカル分離用です。既存のComfyUI環境にこの固定版を上書きしないでください。

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install torch==2.7.1 torchaudio==2.7.1 --index-url https://download.pytorch.org/whl/cu128
.\.venv\Scripts\python.exe -m pip install demucs==4.0.1
```

GPUに合わせて [PyTorchの組合せ](https://pytorch.org/get-started/previous-versions/) を選び、torchとtorchaudioの版を揃えます。[Demucs](https://pypi.org/project/demucs/4.0.1/) はCPUで動作します。`ffmpeg.exe` と `ffprobe.exe` はPATHに通すか、アプリの `ffmpeg/bin/` に置きます。H.264のエンコードに対応するビルドを使ってください。

**websocket-client が未検出の場合**

起動用CMDと同じ場所の [requirements.txt](requirements.txt) に、画像処理用の [Pillow](https://pypi.org/project/Pillow/) と、ComfyUIとの通信に使う [websocket-client](https://pypi.org/project/websocket-client/) が指定されています。いずれもGeneratorを起動するPythonに入れます。モデルフォルダーや `custom_nodes` への配置は不要です。

`No module named 'websocket'` が出たら「環境チェック」→「アプリ・FFmpeg」→「websocket-client」に表示されたコマンドをPowerShellで実行します。`websocket` はプログラム内での読み込み名です。インストールするパッケージ名は `websocket-client` です。アプリ直下の `.venv` を使う場合は次のとおりです。

```powershell
.\.venv\Scripts\python.exe -m pip install "websocket-client>=1.8"
```

アプリを終了して起動用CMDから起動し直し、環境チェックで「確認済み」になったことを確認します。

**ボーカル分離とアップスケールには、Pythonのインストールに加えてモデルファイルが必要です。** 使う機能のファイルを下表から取得し、起動用の `.cmd` と同じ場所にある `models/` 配下の空フォルダーに保存します。ファイル名は変えないでください。

| 機能 | 入手先 | ZIP展開先からの保存場所 |
| --- | --- | --- |
| ボーカル分離（[Demucs](https://github.com/facebookresearch/demucs)、約84 MB） | [955717e8-8726e21a.th をダウンロード](https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th) | `models/demucs/955717e8-8726e21a.th` |
| アップスケール（[EfRLFN](https://github.com/EvgeneyBogatyrev/EfRLFN#model-weights)、約2 MB） | [Google Driveで EfRLFN-4x-model.pt を開いてダウンロード](https://drive.google.com/file/d/1vJgrsz62IAMeS9i2ChDhQGO6UO1ZUXhr/view) | `models/upscale_models/EfRLFN-4x-model.pt` |
| アップスケール（[LiveActionSR Quality](https://huggingface.co/PianoNic/LiveActionSR-2x)、約192 KB） | [quality.safetensors を開いてダウンロード](https://huggingface.co/PianoNic/LiveActionSR-2x/blob/323758788f666034f36e1d7e6628db7816e31ef3/quality.safetensors) | `models/upscale_models/quality.safetensors` |

どちらか一方だけでも使えます。EfRLFNをお使いの場合は、同じフォルダーに `quality.safetensors` を追加して再接続します。表のモデル名から配布元を開けます。EfRLFNのGoogle Driveは、開発者が「Model Weights」の **4×** で案内している配布先です。

### 2. ComfyUIのノード

**ComfyUI v0.37.0以上** が必要です。「環境チェック」で起動中のバージョンを確認できます。古い場合やバージョンを取得できない場合は接続できません。「UI確認用に開く」は引き続き使えます。Colab 11の基準は [ComfyUI 2c75dc1](https://github.com/Comfy-Org/ComfyUI/tree/2c75dc1b379a59e0880619d029607af5169a62ef) です。既に同じノードが動く場合は重複導入を避けてください。

| 機能 | ComfyUI側の準備 |
| --- | --- |
| LTX 2.5 | [ComfyUI-LTX2.5-MSR](https://github.com/liconstudio/ComfyUI-LTX2.5-MSR/tree/03061c18f8a79d26f3c63931dd8e28f5e5d872a6/) を一式インストール。`ComfyUILTX25MSRICLoRALoader` と `ComfyUILTX25MSRMultiReferenceGuide` を使います。MSR V2のLoRAは手順3で別途取得します。 |
| LTX 2.3 | 同梱の `custom_nodes/mv_studio_best_face_id` フォルダーを `ComfyUI/custom_nodes/` にコピーし、下記の `--yunet-only` で検出器も取得します。`MVStudioFaceIDCrop` と `MVStudioBestFaceID` が登録されます。Best Face IDのLoRAは手順3で別途取得します。 |
| 顔補修 | 同梱の `custom_nodes/mv_studio_face_fix` を同様にコピーし、下記の検出器取得を実行します。`MVStudioFacePrepare` と `MVStudioFaceComposite` を使います。さらに [ComfyUI-LTXVideo](https://github.com/Lightricks/ComfyUI-LTXVideo/tree/ced6bad92b82f90028e1e1fd5a37527302550fc5/) を一式インストールします。`LTXVLoopingSampler` はこのパッケージに含まれます。 |
| FLF2Vのメモリ確保 | 同梱の `custom_nodes/ltx25_colab_decode` を同様にコピー。環境チェックで `LTX25ColabAddGuide` を認識済みなら再導入は不要。省略時は標準ガイドを使用 |

動画の復号には標準の `VAEDecode` を使います。旧版の下書きにある復号方式の指定は無視します。

#### 外部ノードを新しく入れる場合

上表のGitHubリンクから「Code」→「Download ZIP」で取得し、展開して `__init__.py` があるフォルダーを丸ごと `ComfyUI/custom_nodes/` に置きます。フォルダー名は下記の例に揃えます。`looping_sampler.py` など単独のファイルを取り出す必要はありません。

以下はすべて、**ComfyUIの `main.py` があるフォルダー**でPowerShellを開いて実行します。`$comfyPython` には、普段そのComfyUIを起動するPythonを指定します。ポータブル版なら通常 `..\python_embeded\python.exe` です。Generatorの仮想環境とは別です。

```powershell
$comfyPython = ".\.venv\Scripts\python.exe"
```

- LTX 2.5用は `custom_nodes/ComfyUI-LTX2.5-MSR/__init__.py` の位置を確認します。
- 顔補修用は `custom_nodes/ComfyUI-LTXVideo/__init__.py` の位置を確認します。手動で設置した場合は依存パッケージも入れます。ComfyUI Managerで「LTXVideo」を検索してLightricksのパッケージを導入する方法もあります。上表のリンクは動作確認した版です。

```powershell
& $comfyPython -m pip install -r .\custom_nodes\ComfyUI-LTXVideo\requirements.txt
```

#### 同梱ノードの顔検出器を取得する場合

LTX 2.3または顔補修を使う場合は、**コピー先**の `setup_detector.py` を実行します。先にOpenCVを確認し、下の2つの取得コマンドは利用する機能の分だけ実行してください。

```powershell
& $comfyPython -c "import cv2; print(cv2.FaceDetectorYN)"
# LTX 2.3 · Best Face ID
& $comfyPython .\custom_nodes\mv_studio_best_face_id\setup_detector.py --yunet-only
# 顔補修 / Face repair
& $comfyPython .\custom_nodes\mv_studio_face_fix\setup_detector.py
```

最初の確認で失敗した場合は、ComfyUI側で `cv2.FaceDetectorYN` を使えるOpenCV（`opencv-python` 等）を確認します。取得コマンドは [VRGDG_CustomNodePack](https://github.com/vrgamegirl19/VRGDG_CustomNodePack) から顔検出用ファイルを取得し、ハッシュを検証して各ノード専用の `assets/` に保存します。両方を使う場合は両方のコマンドが必要です。作業後はComfyUIを再起動します。

**`MVStudioFaceIDCrop` が未検出のとき**は、`ComfyUI/custom_nodes/mv_studio_best_face_id/assets/face_detection_yunet_2023mar.onnx` を確認します。YuNetがないと同梱ノードが登録されません。`--yunet-only` のコマンドを実行し、ComfyUIの起動ログも確認してください。旧環境の `LTXIdentityOverlapConditioning` が認識されていると、切り抜き用の `MVStudioFaceIDCrop` だけが不足と表示される場合があります。

### 3. モデル

[モデル配置表](MODEL_LIST.md) に全機能分の18ファイルをまとめています。使う機能の行で「配布元」からモデルの説明や利用条件を確認し、「ファイル」から指定の版を取得してください。環境チェックで不足モデルを表示したときも、同じ2つのリンクを開けます。

| 機能 | 配布元と内容 |
| --- | --- |
| LTX 2.5 | [Lightricks](https://huggingface.co/Lightricks/LTX-2.5) のモデル一式と [LiconStudio](https://huggingface.co/LiconStudio/LTX-2.5-Multiple-Subject-Reference) のMSR V2 |
| LTX 2.3 | [Kijai](https://huggingface.co/Kijai/LTX2.3_comfy) の本体・投影層・VAE、[Stick9190](https://huggingface.co/Stick9190/gemma-3-12b-it-int8-convrot) のGemma 3、[Lightricks](https://huggingface.co/Lightricks/LTX-2.3) の空間アップスケーラー、[Alissonerdx](https://huggingface.co/Alissonerdx/LTX-Best-Face-ID) のBest Face ID |
| 顔補修 | [Comfy-Org](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) のQwen Image 2.1 Turbo、テキストエンコーダー、VAE |

- `ComfyUI/models/` には選んだLTXの一式と専用LoRA、顔補修用Qwenの3ファイルを配置します。各エンジンは人物参照を含めて確認します。同一ローダー内でファイル名が一意ならサブフォルダーも使えます。同名候補は整理してください。名前の違う量子化モデルへの自動置換は行いません。
- アプリ側の `models/demucs/` と `models/upscale_models/` には使うモデルを置きます。作品の親の `models/` に同じ構成で置くこともできます。

### 4. 起動と検証

ComfyUIを再起動してから `Start_MV_Clip_11_Local.cmd` を開き、接続先を実際のポートに合わせます。例は `http://127.0.0.1:8188` です。初期値は8189です。接続できるのは同じPC上のHTTPサーバーです。

**環境チェック**は作品を選ぶ前でも実行できます。作品の親にモデルを置いた場合は、先に作品か親のパスを入れます。行を展開すると認識したファイル名、ノード名、同名候補、Pythonの読込エラーを確認できます。不足モデルや外部ノードの入手先は別タブで開きます。同梱ノードにはコピー先と必要な検出器の取得方法が表示されます。

| 状態 | 対応 |
| --- | --- |
| 未検出 | 接続先、ノードの起動ログ、モデルの分類とファイル名を確認 |
| 同名候補 | 表示された候補から使う1ファイルだけを同じ名前で残す |
| 確認不可 | サーバー停止中または候補の一覧が取得できない状態。サーバー側の一覧で確認 |
| 要確認 | ライブラリ、CUDAの状態、モデルの破損を確認 |

チェックはComfyUIの公開一覧と、アプリ側のライブラリ・モデル2点のSHA-256を確認します。サーバー側の重みや検出器の完全性、VRAMに収まるかは判定しません。追加後は再チェックして再接続してください。最初は短い1カットで人物参照、音声、保存先を確認してからバッチに進みます。

### 既存環境の再利用

起動Pythonは環境変数 `LTX_LOCAL_PYTHON`、アプリ直下の `.venv`、`python_path.txt` の順で探します。テキストを使う場合はPython実行ファイルの絶対パスを引用符なしで1行に記入します。

ライブラリやモデルを共用する場合は `local-paths.example.json` を `local-paths.json` にコピーし、必要な項目だけ指定します。`/` 区切りの絶対パスまたはアプリからの相対パスが使えます。`demucs_packages` と `upscale_packages` は起動Pythonと互換性のある、信頼できるライブラリフォルダーです。各処理の子プロセスだけに適用します。`demucs_models` と `upscale_models` は対象ファイルが直接入るフォルダーです。モデルは指定先、アプリ、作品の親の順で探します。`portrait_tools` は既存のLTXIdentityOverlapConditioning環境でローカルのYuNetと `optional/` を再利用する場合だけ指定します。設定変更後はアプリを再起動してください。

### 作品を開く

1. MV Clip Prepで準備した `project.json` 入りの作品フォルダーか、その親を選びます。企画の `mv-video-plan.json` はPrepに渡します。作品を別の場所で開くときは、`references/`、`progress/`、`renders/` も含めてフォルダーごと移してください。
2. 使用するLTXと顔補修をチェックし、起動済みのComfyUIに「接続して開く」で接続します。人物参照を含むモデルとノードを接続先の一覧で確認します。選択したうち利用できるLTXが1つ以上あれば、その構成で開きます。使えない機能と不足項目は画面上部に表示されます。機能を追加したら「接続設定」から再接続してください。
3. 両方使える場合、作品標準が未設定ならLTX 2.3で開きます。LTXが1つだけの接続では「今回の標準」が適用され、保存した作品標準は維持されます。別エンジンを個別指定したカットは、設定変更または再接続してから生成します。
4. 新形式 `mv-colab-project/2` ではカットごとの人物参照を `references/` から自動選択します。手動変更は下書きに保存され、「元の設定をロード」で企画の指定に戻ります。旧形式 `/1` も開けます。企画で指定された画像が不足する場合は、作品の `project.json` にある配置先に戻して一覧を更新してください。
5. バッチ中に保存済みのカット番号をクリックすると、先頭の静止画を表示します。動画を見るには右ペインの「再生」を押します。

- 「UI確認用に開く」はComfyUIなしで使えます。下書き、作品標準、分離結果などは実際に保存されます。制作用のデータを変更したくない場合は作品のコピーを選んでください。
- ComfyUIの標準接続先は `http://127.0.0.1:8189` です。動画生成と顔補修は他の作業と併用しないでください。通常の動画生成後に `/free` は送りません。Colabの再起動に相当する場面で、アイドル中のComfyUIにモデル解放を要求します。「詳細設定」から手動でも解放できます。ComfyUIが終了したときは、ご自身で起動して再接続してください。
- 「今すぐ中止」は、動画生成・顔補修で実行中または待機中のジョブをIDで指定して中止します。停止できる工程まで時間がかかることがあります。中止したテイクは保存しません。バッチで現在の1本を保存してから止めるには「このカット後に停止」を選びます。
- 上部の「歌唱」にある「ボーカル分離」を押すと全曲を処理します。完了すると同じ場所で「原曲」（初期値）か「ボーカル」を選べます。各カットの「歌唱ガイド」で個別指定もできます。完成動画には原曲を使います。
- 「詳細設定」で生成・顔補修中の応答待ち時間を変更できます（初期30秒、5〜120秒）。処理状況の確認がタイムアウトしても外部のComfyUIは停止しません。キューを確認し、処理が終わってから再接続してください。
- 作品の renders にMP4、progress に設定と記録、stems に分離結果を保存します。詳細設定は作品の親フォルダーに保存します。ComfyUIの入出力にも処理ファイルが残ります。
- 生成・保存が終わったら、接続欄の右上にある「アプリの終了」を押します。「解放して終了」は接続中のComfyUIからモデルをアンロードします。「解放せず終了」はGeneratorのローカルサーバーだけを停止します。未接続時やUI確認時は「終了する」を選びます。ComfyUIは起動したままです。終了の表示を確認してからブラウザーのタブを閉じてください。

「区間を試聴」「ボーカル試聴」は音声の準備ができ次第、再生します。「全編プレビュー」は選択中の本編カットの最新テイクから再生します。未生成のカットやカットインを選んでいる場合は、再生できる最初の本編カットから始めます。「単体に戻る」では再生を止めます。

左のカット一覧では緑の背景が編集中のカット、水色の枠が映像の再生位置です。枠は再生中（▶）も一時停止中（⏸）も表示されます。気になる場面で水色の行をクリックすると、その映像を止めたまま「1カット」で設定を開けます。再生成後は「全編プレビュー」でそのカットの最新テイクから確認できます。バッチ生成中は再生位置だけが追従し、編集は生成終了後に行えます。

### 実行状況とシステムログ

「実行状況」を開くと、接続先のComfyUIから直近のログを取得します。ComfyUIの起動方法はそのままで、ログファイルの指定は不要です。同じComfyUIを使う別のアプリのログも表示されることがあります。

上にスクロールすると自動追従が止まります。「末尾に戻る」で再開します。UI確認用ではログを取得しません。接続先がログを返せない場合はその旨を表示し、生成処理は続けます。

停止・エラー時は再起動する前に「実行状況」→「エラー報告を保存」を押してください。処理内容、接続先のComfyUIの応答、メモリ量、エラーやログから抽出できた技術情報をJSONで保存します。応答がなくても画面の最終記録を利用できます。自動送信はありません。共有前に内容を確認してください。

### 生成モード・音源と追加カット

「1カット」の番号の横でI2VとFLF2Vを切り替えます。FLF2Vでは終了画像が必要です。I2Vに戻しても終了画像の選択は残ります。同じカットを曲に合わせたまま別テイクにするには、「歌唱ガイド」で「音源参照なし」を選びます。開始・終了秒と原曲の試聴を保ち、映像生成には音源を渡しません。保存MP4には原曲が入ります。「音源なし」では秒数で長さを指定し、無音のMP4を生成します。作品の音源に戻すと以前の区間を使います。切り替え時に長さや区間を確認してください。

「＋ カット追加」で白紙、既存設定の複製、生成テイクの設定の複製、再生中または一時停止中の映像のフレームから作成できます。画像は共有し、シード値は指定時のみコピーします。記録のないテイクは既存カットの設定から複製してください。白紙とフレームからの作成は3秒の無音I2Vが初期値です。

追加カットには `AD001` から順に番号を付けます。本編の全編プレビューからは外れます。バッチ・顔補修・アップスケールは利用できます。「元の設定をロード」は企画時または追加時の設定に戻します。差し替えた画像は画像メニューで戻します。追加カットだけを一覧から削除でき、動画や画像は保持されます。番号は再利用しません。作品を移す場合は `progress/extra-cuts.v1.json` を含めて `progress/` と素材を保持してください。

### 画像の変更

「1カット」の「人物参照」または「顔補修」の「本人参照（任意）」から「PCから取得…」で写真を追加できます。PNG・JPEG・WebP（20 MB以内）を選ぶと、作品の `references/` にコピーして自動選択します。同名の画像は連番で保存します。「1カット」から追加すると人物参照がオンになり、このカットの下書きに保存されます。通常生成と顔補修の選択は独立しています。補修が終わると、右の「結果を再生」が緑色になります。

**開始画像・終了画像の差し替え**　中央の「1カット」で画像の横にあるカット番号を確認し、サムネイルを押します。PCの画像（PNG、JPEG、WebP、BMP、20 MB以内）または作品内の4フォルダから画像を選び、「この画像を使う」を押します。以前PCから取り込んだ画像は「差し替え画像 · replacements」から選び直せます。作品内の画像は選んだ場所を直接参照するので、使用中のファイルは移動・削除しないでください。I2Vは開始画像、FLF2Vは開始・終了画像を個別に変更できます。変更済みの画像には緑の枠が付きます。戻すときは同じサムネイルから「元画像に戻す」を押します。

人物参照と顔補修の「本人参照（任意）」では「作品内の画像から選択…」を開き、フォルダを切り替えて画像を選び、「この画像を使う」を押します。どちらもスナップショットなどを使えます。選んだ画像は references にコピーし、ファイル名が違っても内容が同じなら既存ファイルを使います。BMPはPNGに変換します。

**静止画を見る**　「静止画」タブで、作品内の開始・終了画像（images）、人物参照画像（references）、差し替え画像（replacements）、スナップショット（snapshots）を閲覧できます。フォルダを選ぶと12枚ずつ表示します。後者2つは更新が新しい順、ほかはファイル名順です。外部で画像を追加したら「更新」を押します。

中央の画像を選ぶと右にプレビューとファイル名、元の寸法、容量が出ます。プレビューを押すと拡大し、左右キーでページをまたいで移動できます。Escで閉じます。閲覧中もカットの設定は変わりません。画像を差し替えるときは「1カット」を開きます。

**スナップショット**　動画の下の「スナップショット」を押すと、その瞬間の映像を動画と同じ解像度でPNGに保存します。一時停止中も使えます。開始画像や読み込み中の縮小画像、生成・保存などの処理中は使えません。通し再生では画面に映っているテイクを記録します。後で同じ作品のどのカットにも使えます。

差し替えは次の生成から有効です。前回の生成時と画像が異なるカットは「素材変更」となり、未生成バッチの対象に入ります。元の企画、他のカット、生成済みのテイクは残ります。作品を移すときは `snapshots/`、`replacements/`、画像の割り当てを記録した `progress/input-images.v1.json` も一緒に移してください。

### 本編を見ながら再生成

本編プレビュー中にテイク欄を開くと、その場で一時停止して単体表示に戻ります。別のテイクを選ぶと先頭画像が表示されます。単体でも「＜」「＞」や「テイク確認」のカット欄で移動すると、左の水色の枠と「1カット」の再生成ボタンが追従します。中央の編集内容とバッチの開始位置は変わりません。設定を開くには左の水色の行をクリックします。本編の連続再生で前の映像が残る間は、そのカットが対象です。映像も先頭画像も確認できない間は「映像待ち」となります。単体に戻って同じカットのテイクを比較している間も対象は変わりません。押すと編集中の下書きを保存し、対象カットの現在の設定で新しいテイクを作ります。過去のテイクを選んでも当時の設定には戻りません。毎回シードを変えるには、対象カットのSeedを `-1` にします。

### テイクごとのSeed

「1カット」の生成ボタンの横で1〜4回を選べます。Seedが `-1` なら毎回ランダム、固定なら指定値から1ずつ増やして別テイクに保存します。元のSeed欄は維持し、回数は実行開始時に1回へ戻します。「この生成後に停止」で現在のテイクを保存して終了します。「今すぐ中止」は現在の生成も止めます。バッチは各カット1回です。

**MSR 前フレーム**　LTX 2.5で人物参照（MSR V2）を使うと、冒頭の乱れを避けるため、初期設定では前に12F（0.5秒）追加して生成し、保存時に切り落とします。先頭の構図は開始画像からずれる場合があります。保存する動画の長さと音源区間は変わりません。

「詳細設定」→「MSR 前フレーム標準値」で全作品の標準値を変更できます。「1カット」→「カット詳細」→「MSR 前フレーム」でそのカットだけ標準または0〜24Fを選べます。0Fを選ぶと前を追加しません。通常の前フレーム設定は保持され、人物参照をオフにするかLTX 2.3に切り替えると元に戻ります。後フレームは従来どおりです。

右の「生成時の設定」でテイクのSeed、生成方式、前後フレームやプロンプトを確認できます。中央の「1カット」の画像や試聴は次回の生成用です。新規テイクには使用画像の縮小版も記録します。ランダム（`-1`）でも実際に使った値を `progress/` に保存します。再利用するには「コピー」を押し、「1カット」→「カット詳細」のSeed欄に貼り付けます。テイクを選ぶだけでは設定は変わりません。顔補修では補修Seedと、分かる場合は元動画のSeedを別々に表示します。履歴にSeedがない過去の動画は「記録なし」と表示します。

### カットの選択

左のカット一覧や前後の矢印でカットを選ぶと、「1カット」で設定を開きます。「顔補修」ではそのまま最新テイクに切り替わります。「アップスケール」では解像度を保って「個別テイク」に切り替え、最新テイクを選び、上書きのチェックを外します。テイクがなければ補修・アップスケールは実行できません。「次の未生成」は対象があれば常に「1カット」を開きます。

新しいバッチは左で選んだカットから始まります。開始位置を保って設定だけを直すには、中央の実行順リストでカット番号を押し、編集後に「バッチ」に戻ります。中断したバッチの残りは保持されます。

### アップスケール

「UI確認用に開く」でもこのPCのCUDA GPUで実際に処理できます。ComfyUIは不要です。動画生成・顔補修を終えてから「アップスケール」を開きます。

1. LiveActionSR Quality（2倍・滑らかな仕上がり）はFHD（標準、保存先 `FHD2`）と720p（`720P`）、EfRLFN（4倍・質感を残す仕上がり）はFHD（`FHD`）とWQHD（`WQHD`）を選べます。2種類のFHDは同じテイクでも別に保存されます。横長は720pが1280×720、FHDが1920×1080、WQHDが2560×1440。中央を16:9に調整し、縦長は9:16で縦横が逆になります。正方形は切り取らず、それぞれ960、1440、1920ピクセル四方です。24 fps、フレーム数、音声を維持します。
2. 「最新テイク一式」はカットインを含めて各カットの最大番号、「全テイク」は認識できる全テイクです。「個別テイク」は右の「テイク確認」で対象を選びます。画面下の処理ボタンで開始します。
3. 「未生成」「未処理」が両方0なら最新テイクが揃っています。右で処理結果を再生できます。選んだモデル・解像度に応じて、作品の `upscaled/` 内に保存します。過去に出力した別テイクは残ります。

ファイル名はテイク番号の直後に `UP_FHD2`、`UP_720P`、`UP_FHD`、`UP_WQHD` のいずれかが入ります。例として、`renders/` の `C013_T02_LTX25_曲名_095_126-103_482.mp4` をEfRLFNのFHDにすると `C013_T02_UP_FHD_LTX25_曲名_095_126-103_482.mp4` になります。末尾の配置時刻は変わりません。旧版で元動画と同名のまま保存した出力も使えます。新しい名前に切り替えるには「個別テイク」で上書きして再処理します。

中止後は再実行すると `progress/upscale/` の記録をもとに完成分を飛ばします。元動画が変わった場合は再処理し、記録のない同名出力は個別に上書きを確認します。外部で変更したら「動画一覧を更新」を押します。

モデルを追加したら、接続設定から作品を開き直します。

### テイクの削除

右の「テイク確認」でカットとテイクを選択して「削除」を押します。処理中や残り1本のときは使えません。**UI確認用でも実際に削除します。** 確認画面のカット番号とファイル名を確認してください。アプリから取り消せません。

選んだMP4、対応するサムネイル、`upscaled/` 内の4種類の出力フォルダー直下にある同じテイクのMP4（新旧両方の名前）が対象です。別テイクの顔補修結果、試験用12の実行別フォルダー、下書きは残ります。残った最大番号が最新です。`progress/take-numbers.v1.json` が発行済み番号を記録するので、作品と一緒に保管し、旧版との併用や同じ作品の同時編集を避けてください。

### 生成後の編集

<a href="https://cityedge.github.io/mv-clip-studio-web/" target="_blank" rel="noopener noreferrer">MV Clip Studio Web</a> は、MV Clip Prepの企画（`project.json`）に沿って生成したクリップを曲に合わせて並べ、1曲のMVに仕上げるブラウザーアプリです。リンク先からユーザーマニュアルも開けます。

## English

Video generation uses standard `VAEDecode` and ignores decoder preferences in older drafts. The optional `ltx25_colab_decode` folder provides FLF2V memory reservation. If the setup check already detects `LTX25ColabAddGuide`, keep your installed copy.

### Setup

1. Extract to a writable directory on Windows with an NVIDIA GPU. Open PowerShell next to the launcher. To use an existing Python, put its absolute `python.exe` path on one line in `python_path.txt` (UTF-8 without BOM, no quotes). Check the priority below before installing.

   ```powershell
   .\Start_MV_Clip_11_Local.cmd --setup
   ```

   Check the displayed Python path and proposed additions. Enter `y` to install or press Enter to cancel. The command needs pip with `--dry-run --report` support and stops if pip would replace an installed package. Normal startup and Check setup are read-only with respect to packages.

   | Launcher arguments | Adds missing packages | Prerequisites |
   |---|---|---|
   | `--setup` | Pillow ≥10 and websocket-client ≥1.8 | Python and pip |
   | `--setup vocals` | Basic packages, Demucs 4.0.1, NumPy, Julius and dependencies | Matching torch and torchaudio |
   | `--setup upscale` | Basic packages and NumPy | CUDA-enabled torch |
   | `--setup all` | All three groups | Matching CUDA torch and torchaudio |

   Setup leaves the PyTorch stack untouched. Features with `demucs_packages` or `upscale_packages` in `local-paths.json` are skipped. Check these external paths separately. Restart Generator and run Check setup. Tk is optional for the folder picker. The bundled face nodes use OpenCV in ComfyUI. Only the legacy app-side face crop without `MVStudioFaceIDCrop` needs local OpenCV, NumPy and YuNet.

   For a **fresh** virtual environment, follow the `py -3.10 -m venv .venv` example above. Do not apply its pinned versions to an existing shared environment. Choose the [PyTorch build](https://pytorch.org/get-started/previous-versions/) for your GPU. Put FFmpeg with H.264 encoding and ffprobe on PATH or under `ffmpeg/bin/`.

   **Missing websocket-client**　[requirements.txt](requirements.txt) next to the launcher lists [Pillow](https://pypi.org/project/Pillow/) for images and [websocket-client](https://pypi.org/project/websocket-client/) for ComfyUI communication. Install both in the Python shown under **Check setup → App & FFmpeg → Python**. The launcher prefers `LTX_LOCAL_PYTHON` over the app's `.venv` and then `python_path.txt`.

   For `No module named 'websocket'`, run the PowerShell command shown under **websocket-client**. The import name is `websocket` but the package is `websocket-client`. With the app's own environment, run `.\.venv\Scripts\python.exe -m pip install "websocket-client>=1.8"`. Restart the app and check again.

   Download the weights separately for each feature you use. Extract the ZIP first. The two empty folders below are relative to the app launcher.

   - Vocals · Save [955717e8-8726e21a.th](https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th) (84 MB) in `models/demucs/`. Installing the [Demucs](https://github.com/facebookresearch/demucs) Python package alone does not supply this file.
   - Upscaling · Download [EfRLFN-4x-model.pt](https://drive.google.com/file/d/1vJgrsz62IAMeS9i2ChDhQGO6UO1ZUXhr/view) (2 MB) from Google Drive into `models/upscale_models/`. The developers link to this file in [EfRLFN’s Model Weights table](https://github.com/EvgeneyBogatyrev/EfRLFN#model-weights) under **4×**.
   - [LiveActionSR Quality](https://huggingface.co/PianoNic/LiveActionSR-2x) · Add [quality.safetensors](https://huggingface.co/PianoNic/LiveActionSR-2x/blob/323758788f666034f36e1d7e6628db7816e31ef3/quality.safetensors) (~192 KB) to `models/upscale_models/` and reconnect. Either upscaler can be used on its own.

2. Use **ComfyUI v0.37.0 or later**. Check setup shows the running version. A missing or older version blocks connection. Open without ComfyUI remains available. Install only the node packages you need. For the two GitHub packages, use **Code → Download ZIP** and copy the entire folder containing `__init__.py` to `ComfyUI/custom_nodes/`. Remove the revision suffix from the folder name. Skip packages already working.

   - LTX 2.5 · Install the full [ComfyUI-LTX2.5-MSR](https://github.com/liconstudio/ComfyUI-LTX2.5-MSR/tree/03061c18f8a79d26f3c63931dd8e28f5e5d872a6/) package for `ComfyUILTX25MSRICLoRALoader` and `ComfyUILTX25MSRMultiReferenceGuide`.
   - LTX 2.3 · Copy the bundled `custom_nodes/mv_studio_best_face_id` folder into `ComfyUI/custom_nodes/`. Run the YuNet command below to enable `MVStudioFaceIDCrop` and `MVStudioBestFaceID`.
   - Face repair · Copy the bundled `mv_studio_face_fix` folder the same way for `MVStudioFacePrepare` and `MVStudioFaceComposite` and run its detector script. Install the full [ComfyUI-LTXVideo](https://github.com/Lightricks/ComfyUI-LTXVideo/tree/ced6bad92b82f90028e1e1fd5a37527302550fc5/) package for `LTXVLoopingSampler`. You can also install Lightricks’ LTXVideo through ComfyUI Manager.
   - Optional FLF2V memory reserve · Copy the bundled `ltx25_colab_decode` folder if `LTX25ColabAddGuide` is missing.

   Run the applicable lines from the folder with ComfyUI's `main.py` using **ComfyUI's Python** (typically `..\python_embeded\python.exe` for Portable).

   ```powershell
   $comfyPython = ".\.venv\Scripts\python.exe"
   # Manually installed ComfyUI-LTXVideo only
   & $comfyPython -m pip install -r .\custom_nodes\ComfyUI-LTXVideo\requirements.txt
   # Verify OpenCV before setting up either detector
   & $comfyPython -c "import cv2; print(cv2.FaceDetectorYN)"
   # LTX 2.3
   & $comfyPython .\custom_nodes\mv_studio_best_face_id\setup_detector.py --yunet-only
   # Face repair
   & $comfyPython .\custom_nodes\mv_studio_face_fix\setup_detector.py
   ```

   The scripts fetch detector files from [VRGDG_CustomNodePack](https://github.com/vrgamegirl19/VRGDG_CustomNodePack), verify them and save them in separate `assets/` directories. If `MVStudioFaceIDCrop` is missing, check for `ComfyUI/custom_nodes/mv_studio_best_face_id/assets/face_detection_yunet_2023mar.onnx` and inspect the ComfyUI startup log. An older `LTXIdentityOverlapConditioning` node can satisfy the identity check while the crop node is still missing. Existing setups can use `portrait_tools` in `local-paths.json` to reuse a trusted folder with the YuNet file and `optional/` for app-side cropping. New installations can use the bundled nodes without this setting.

3. Find the weights for your features in [MODEL_LIST.md](MODEL_LIST.md). Use **Repository** to check documentation and access terms, then **File** to get the exact version. **Check setup** also shows both links for missing weights. Download each engine’s portrait LoRA separately. Use unique filenames within each loader. The app also accepts Demucs and both upscalers under the project parent's `models/`. Restart ComfyUI, check again and reconnect after changes.

   - LTX 2.5 · [Lightricks](https://huggingface.co/Lightricks/LTX-2.5) models and [LiconStudio](https://huggingface.co/LiconStudio/LTX-2.5-Multiple-Subject-Reference) MSR V2.
   - LTX 2.3 · [Kijai](https://huggingface.co/Kijai/LTX2.3_comfy) transformer, projection and VAEs, [Stick9190](https://huggingface.co/Stick9190/gemma-3-12b-it-int8-convrot) Gemma 3, [Lightricks](https://huggingface.co/Lightricks/LTX-2.3) spatial upscaler and [Alissonerdx](https://huggingface.co/Alissonerdx/LTX-Best-Face-ID) Best Face ID.
   - Face repair · [Comfy-Org](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) Qwen Image 2.1 Turbo, text encoder and VAE.

4. Launch `Start_MV_Clip_11_Local.cmd`. Set the local HTTP port (default 8189). Click **Check setup** even without a project. Enter the project path first if it contains shared model locations. Expand the rows to see missing nodes, ambiguous model names, or import errors. Checks use ComfyUI listings, local worker imports and SHA-256 for the two app weights. Server weights, detector files and VRAM capacity require a test render. Reconnect after changes.

For an existing installation, the launcher tries `LTX_LOCAL_PYTHON`, the local `.venv`, then a one-line `python_path.txt`. Copy `local-paths.example.json` to `local-paths.json` to reuse trusted, Python-compatible worker directories (`*_packages`) or model directories (`*_models`). Use absolute paths with forward slashes or paths relative to the app. Restart after editing.

Open the folder prepared by MV Clip Prep containing `project.json` or its parent. Keep `references/`, `progress/` and `renders/` with the project. The local app supports `mv-colab-project/1` and `/2`. Each planned portrait is selected from `references/`. Manual changes persist in the cut draft until you load the original settings. A saved batch row shows the first frame. Press Play for the video.

Select LTX engines and optional face repair. Connect checks the local ComfyUI node and model lists, including person reference support. Missing groups are listed above the editor. Reconnect under Connection to check again. With both engines available, projects without a saved engine default open with LTX 2.3. A single available engine becomes the session default without changing the saved project default. Explicit overrides for unavailable engines remain blocked. Advanced → Release models only requests an unload when the local server is idle.

Advanced settings control the status timeout during generation and face repair (default 30 seconds, range 5–120). A timeout leaves the external ComfyUI server running. Check its queue and reconnect once idle.

**Multiple takes**　In Single, choose 1–4 takes beside Generate or Retake. Seed `-1` gives a fresh random value each time. A fixed seed increments by one per take. The seed field stays unchanged and the count resets to 1 on start. Stop after take saves the current take before stopping. Cancel now interrupts it. Batch still runs once per cut.

**MSR pre-frames**　LTX 2.5 with a person reference (MSR V2) generates 12 extra frames (0.5 s) at the start by default and trims them to reduce opening artifacts. The first visible frame may differ from the start image. The saved duration and audio interval stay unchanged.

Set Default MSR pre-frames in Advanced settings across projects. In Single → Cut details → MSR pre-frames, choose Default or 0–24 frames for the cut. Choose 0F to disable the extra lead-in. Switching off the reference or selecting LTX 2.3 restores your normal pre-frame choice. Post-frames are unchanged.

**Seeds per take**　The right pane shows the displayed take’s seed in Take settings. You can also review the method, frame padding, prompt and saved input thumbnails for new takes. The images and audio preview in Single are for the next render. Even with random seed (`-1`), the actual value is saved in `progress/`. To reuse it, click Copy and paste into Single → Cut details → Seed. Selecting a take leaves the editor unchanged. Repaired takes show the repair seed and, when available, the source video seed separately. Older videos without a saved seed show “Not recorded”.

**Retakes during preview**　Open the take dropdown during Sequence to pause in place and switch to Single playback. Choosing another take shows its first frame. Use the preview arrows or cut selector in Single playback to move the blue outline and the Single tab's Retake target. The editor and batch start stay put. Click the outlined row to open its settings. During sequence playback, a held frame remains the target. If no frame is available, wait for the preview before generating. Comparing other takes of that cut keeps the same target. Retake saves your edits and uses the target cut’s current settings. Choosing an older take does not restore its settings. Set Seed to `-1` on that cut for a fresh random seed each time.

**Replace an input image**　In Single, check the cut ID beside the thumbnails, then click a thumbnail. Choose a file from your computer (PNG, JPEG, WebP or BMP up to 20 MB) or an image from any of the four project folders and click Use this image. To reuse a previous import, choose Replacements. Keep the selected project files in place because the cut links to them directly. I2V has a start image. FLF2V lets you change the start and end independently. A green outline marks a replacement. Click the thumbnail and Restore original to undo it.

In Person reference or Face repair’s Identity menu, choose “Choose from project…”. Select a folder and an image, then click “Use this image”. Generator copies the image to references, reusing a byte-identical file even if its name differs. BMP files are converted to PNG.

**Browse stills**　In Stills, choose a project folder to view up to 12 images per page. Start and end images (images) and person references (references) are sorted by name. Replacements (replacements) and snapshots (snapshots) appear newest first. Click Refresh after adding files outside Generator.

Select a thumbnail to see a preview, filename, original dimensions and file size. Click the preview to enlarge it. Use the left and right arrow keys to move across pages and Esc to close. Browsing leaves your cut settings intact. To replace an image, go to Single.

**Snapshots**　Click Snapshot below a playing or paused video to save the displayed frame as a PNG at the video's native resolution. This works during Sequence and captures the visible take. Wait for the video to load and for any running jobs or saves to finish. Pick the saved frame from either thumbnail on any cut of this project.

The new input applies to future renders of this cut. A change since the last successful render marks the cut as Changed for pending batches. The plan, other cuts and earlier takes stay intact. When moving a project, include `snapshots/`, `replacements/` and `progress/input-images.v1.json`.

**Selecting a cut**　Use the cut list or the previous and next arrows to open a cut in Single. Face repair stays open and selects the latest take. Upscale keeps the resolution, switches to One take, selects the latest take and clears the replacement checkbox. Both tools disable processing for cuts without a take. Next pending opens Single when a pending cut is available.

A new batch starts at the cut selected on the left. To edit a cut without changing the start, click its ID in the batch queue, then return to Batch. An interrupted queue keeps its remaining cuts.

**Stop now** cancels the queued or running generation or repair job by ID. Allow time for the current operation to reach a stopping point. The cancelled take is discarded. To finish and save the current take in a batch, choose **Stop after cut**.

Audio and Hear vocals start playback when the audio is ready. Sequence starts with the latest take of the selected main cut, or the first available main cut when a pending cut or an insert is selected. Single stops playback.

The green row is the cut in the editor. A blue outline follows the displayed video during playback (▶) and pause (⏸). Click that row to open Single and keep the current frame paused. After regenerating, click Sequence to review the new take from that cut. During a batch the outline still follows playback. Wait until the batch finishes to edit.

**Upscale** works in UI mode with the local CUDA runtime, independently of ComfyUI. LiveActionSR Quality (2×) gives a smoother finish in FHD (default, `FHD2`) or 720p (`720P`). EfRLFN (4×) retains more texture in FHD (`FHD`) or WQHD (`WQHD`). The two FHD versions are stored separately. Centered 16:9 outputs are 1280×720, 1920×1080 or 2560×1440. Portrait swaps the dimensions. Square keeps the full frame at 960, 1440 or 1920 pixels per side, respectively. Audio, frame count and 24 fps are retained. Choose Latest per cut (highest take number including inserts), All takes or One take from Preview. Use the bottom action. Play the result in Preview. Check pending and missing counts before using the selected output folder in `upscaled/`. Each folder retains earlier takes. Repeating the task skips matching results tracked in `progress/upscale/`. Use One take to confirm replacement.

New outputs add `UP_FHD2`, `UP_720P`, `UP_FHD` or `UP_WQHD` after the take number, as in `C013_T02_UP_FHD_LTX25_song_095_126-103_482.mp4`. The source name and trailing time range stay intact. Legacy outputs with the same name as the source still work. To replace one with a tagged output, enable overwrite under One take and run it again.

**Delete** in Preview removes a selected take even in UI mode. Check the filename and cut before confirming. The last take is protected. There is no in-app undo. Deletion includes the matching thumbnail and matching MP4s under both new and legacy names directly in all four output folders in `upscaled/`. Separate repair takes, dated runs from notebook 12 and drafts remain. Keep `progress/take-numbers.v1.json` to prevent number reuse. Only one app should write to each project.

UI mode allows editing, preview and CPU separation without a GPU server. Changes persist even in UI mode. Use a project copy for testing.

Connect to your idle local ComfyUI for generation and repair. Normal generation does not send `/free` after each cut. The app requests memory release in place of Colab restarts. If the server exits, start it yourself and reconnect. ComfyUI retains its uploaded inputs and outputs. Models are excluded from the ZIP.

Click Separate vocals next to Guide in the header to process the whole song. When ready, the button becomes a menu with Mix (initial default) and Vocals. Each cut can override that choice. MP4s retain the original mix.

After processing and saving finish, click **Exit app** at the top right of the connection panel. **Release and exit** unloads models from the connected ComfyUI. **Exit without releasing** stops only the local Generator server. When disconnected or in UI mode, choose **Exit**. ComfyUI stays running. Close the browser tab after the confirmation appears.

Select “Choose from computer…” under Person reference in Single or Identity (optional) in Face repair. Generator copies the PNG, JPEG or WebP (up to 20 MB) to the project's `references/` folder and numbers duplicate names. In Single, this enables Person reference and saves the selection in the current cut’s draft. The two tabs keep separate selections. The Result button turns green when the repaired take is ready.

### Monitor and system log

Monitor reads recent entries from the connected ComfyUI instance. No startup changes or log file configuration are required. Entries may include other applications using that instance. Scroll up to pause following and click Jump to end to resume. UI preview does not connect to ComfyUI. If logs are unavailable, the panel explains this and generation continues.

If a job stalls or fails, click Monitor → Save error report before restarting. The JSON includes job details, ComfyUI responsiveness, memory and technical excerpts from logs and errors. If the app is unreachable, the open form uses its last sample. Review the file before sharing it manually.

### Alternate shots

In Single, switch I2V and FLF2V beside the cut ID. Choose an end image for FLF2V. For another take with the same timing, choose No audio guide under Vocal guide. The start and end times stay in place. You can audition the original mix and hear it in the saved MP4. The model receives no audio. Choose No audio to set a duration in seconds and save a silent MP4. Check duration or the restored song range in Cut details.

Use + Add cut for a blank shot, a copy of a cut or recorded take, or the current video frame. Choose which settings to copy. Seed is opt-in. Image files are shared. Blank and frame-based shots start as three-second silent I2V clips. Extra IDs start at `AD001`. Extras support batches, repairs and upscaling and are excluded from Sequence. Removing an extra retires its ID and keeps its media. Move the full project including `progress/extra-cuts.v1.json`.

### Editing your clips

<a href="https://cityedge.github.io/mv-clip-studio-web/" target="_blank" rel="noopener noreferrer">MV Clip Studio Web</a> is a browser editor that uses your MV Clip Prep plan (`project.json`) to arrange generated clips in time with the song. You can open the editor’s user manual on the same site.
