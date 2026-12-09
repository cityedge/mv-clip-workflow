"""Build self-contained user notebooks and supporting release documents."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

HERE = Path(__file__).resolve().parent
NEXT = HERE.parents[1]
WORKSPACE = NEXT.parent
MANIFEST = json.loads((HERE / "manifest.json").read_text("utf-8"))
VERSION = MANIFEST["version"]
SUFFIX = VERSION.replace(".", "_")
OUTPUT = WORKSPACE / "output" / "ltx25-colab" / f"LTX25_Colab_v{VERSION}"
CPU_NAME = f"LTX25_Colab_01_Prepare_CPU_v{SUFFIX}.ipynb"
GPU_NAME = f"LTX25_Colab_02_Generate_GPU_v{SUFFIX}.ipynb"
UPLOAD_TEST_NAME = f"LTX25_Colab_00_Upload_Test_CPU_v{SUFFIX}.ipynb"
BONUS_NAME = "Join_MP4_and_Audio.bat"
BONUS_README = "BONUS_README_JA_EN.md"
ARCHIVE_PATH = OUTPUT.parent / f"LTX25_Colab_v{VERSION}.zip"


def notebook(cells, name, gpu=False):
    built = []
    for i, (kind, source) in enumerate(cells):
        cell = {"cell_type": kind, "metadata": {}, "id": f"ltx25-{i:02d}", "source": source.splitlines(keepends=True)}
        if kind == "code":
            cell["metadata"]["cellView"] = "form"
            cell.update(execution_count=None, outputs=[])
        built.append(cell)
    metadata = {"colab": {"name": name, "provenance": [], "toc_visible": True},
                "kernelspec": {"display_name": "Python 3", "name": "python3"},
                "language_info": {"name": "python"}}
    if gpu:
        metadata.update(accelerator="GPU")
        metadata["colab"].update(gpuType="A100", machine_shape="hm")
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": metadata, "cells": built}


def model_links():
    lines = ["## 自動ログインがうまくいかない場合：手動ダウンロード / If browser sign-in fails: manual download\n\n",
             "①でフォルダーを用意し、②のモデルページでログイン・利用条件への同意を済ませてください。\n",
             f"[LTX-2.5トップページを開く / Open LTX-2.5 model page](https://huggingface.co/{MANIFEST['repo_id']})\n\n",
             "下のリンクからPCにダウンロードし、対応するDriveフォルダーへアップロードします。ファイル名は変えないでください。\n",
             "Run ① to create folders and accept the model terms in ②. Download each file to your computer, then upload it to the matching Drive folder. Keep the filenames unchanged.\n\n",
             "保存先 / Destination: `マイドライブ / My Drive / LTX25_Colab / models /`\n\n",
             "| ファイル / File | 容量 / GB | 保存先フォルダー / Folder |\n|---|---:|---|\n"]
    for model in MANIFEST["files"]:
        url = f"https://huggingface.co/{MANIFEST['repo_id']}/blob/{MANIFEST['revision']}/{model['folder']}/{model['name']}"
        lines.append(f"| [{model['name']}]({url}) | {model['bytes']/1e9:.2f} | `{model['folder']}/` |\n")
    lines.append("\nアップロードがすべて完了したら、③を飛ばして④で確認・保存確定し、⑤へ進みます。④ですでにDriveを接続解除している場合は、先に①を再実行してください。\n\nAfter all uploads finish, skip ③, run ④ to check and finish saving, then follow ⑤. If Drive was disconnected by ④, rerun ① first.\n")
    return "".join(lines)


def cpu_notebook(name=CPU_NAME, gpu_name=GPU_NAME):
    helpers = "\n\n".join((HERE / name).read_text("utf-8") for name in
                           ("prepare.py", "maintenance.py", "browser_controller.py"))
    worker = (HERE / "browser_worker.py").read_text("utf-8")
    setup = '''#@title {display-mode: "form"}
DRIVE_ROOT = "/content/drive/MyDrive/LTX25_Colab" #@param {type:"string"}

''' + helpers + "\nMANIFEST = " + repr(MANIFEST) + "\n_BROWSER_WORKER = " + repr(worker) + "\nprepare_folders(MANIFEST, DRIVE_ROOT)\n"
    return notebook([
        ("markdown", f"""# LTX 2.5 — モデルの準備 / Prepare models

cityedge · v{VERSION} · 日本語 / English

初回に使う**CPU用ノートブック**です。モデルをGoogle Driveに保存したら、次回からはGPU版だけで動画を作れます。
Driveの空き容量は60GB程度、Colab内の一時ディスクは22GB程度を用意してください。

上から①〜⑤の順に進みます。自動ログインが使えない場合の手動ダウンロード手順は後半にあります。

Use this **CPU notebook** for initial setup. Once the models are on Drive, use the GPU notebook for future sessions.
Allow about 60 GB of free Drive space and 22 GB of local Colab disk space. Follow ①–⑤; manual downloading is explained below if browser sign-in does not work.
"""),
        ("markdown", "## ① 保存フォルダーを作る / Create folders\n下のセルを実行し、Google Driveへの接続を許可します。保存先は通常そのままで構いません。\n\nRun the cell and allow Google Drive access. The default destination is suitable for most users.\n"),
        ("code", setup),
        ("markdown", """## ② Hugging Faceでライセンスに同意する / Accept the model license

**[LTX-2.5トップページを開く / Open LTX-2.5 model page ↗](https://huggingface.co/Lightricks/LTX-2.5)**

1. リンク先でHugging Faceにログインします。アカウントがなければ作成してください。
2. ページに表示されるライセンス・アクセス条件を確認し、同意します。
3. 同意が済んだら、このノートブックの③へ戻ります。同意済みの場合は再度の同意は不要です。

Open the link, sign in to Hugging Face (or create an account), and review and accept the license and access conditions. Then return to ③. If you already accepted, continue directly.

この同意と、次のColab用のブラウザ承認は別の手続きです。どちらも同じHugging Faceアカウントを使ってください。
Model access and the next browser approval are separate steps. Use the same Hugging Face account for both.
"""),
        ("markdown", """## ③ ブラウザでログインして自動ダウンロード / Sign in and download

下の「ライセンス同意済み」をオンにして実行します。表示される**「認証ページを開く」**を押し、ブラウザで承認してください。確認コードを求められたら、セルに表示されたコードを入力します。

承認するとダウンロードが始まります。このセルは実行中のまま待ってください。すでに配置済みのモデルは再利用します。
手動のトークン発行・設定は不要です。

Check “License accepted” below and run the cell. Open the approval link, approve in your browser, and enter the displayed code if asked. Leave the cell running; downloads start after approval. Existing models are reused. No manual token setup is needed.
"""),
        ("code", '''#@title {display-mode: "form"}
#@markdown **②のモデルページでライセンス同意済み / License accepted on the model page in ②**
LICENSE_CONFIRMED = False #@param {type:"boolean"}
if "MANIFEST" not in globals():
    raise RuntimeError("先に①を実行してください / Run ① first")
browser_download(MANIFEST, DRIVE_ROOT, _BROWSER_WORKER, license_confirmed=LICENSE_CONFIRMED)
'''),
        ("markdown", """## ④ ファイルを確認し、Driveへの保存を確定する / Check files and finish saving

③のダウンロードが終わったら実行します。5ファイルの配置を確認し、Driveへの保存を確定して接続を解除します。
**完了の表示が出るまで、CPUランタイムを削除しないでください。** 不足があれば③で取得します。保存エラーの場合はランタイムを残して④を再実行してください。

Run after downloading. This checks that all five files are present, finishes pending Drive writes and disconnects Drive.
**Keep the CPU runtime until the completion message appears.** Use ③ for missing files; keep the runtime and retry ④ if saving fails.
"""),
        ("code", '''#@title {display-mode: "form"}
if "MANIFEST" not in globals():
    raise RuntimeError("先に①を実行してください / Run ① first")
if check_models(MANIFEST, DRIVE_ROOT):
    finish_drive()
'''),
        ("markdown", f"""## ⑤ GPU版で動画を作る / Continue in the GPU notebook

④で保存確定の完了が表示されたら、Colabの**「ランタイム → ランタイムを接続解除して削除」**でCPUランタイムを終了します。
続いて、配布ZIP内の **`{gpu_name}`** をColabで開いてください。「ファイル → ノートブックを開く → アップロード」から選べます。

GPU版はA100・ハイメモリが初期設定です。L4・ハイメモリでも利用できます。GPU版の①から進めてください。

After ④ finishes, choose **Runtime → Disconnect and delete runtime**. Open **`{gpu_name}`** from the release ZIP in Colab using File → Open notebook → Upload. A100 with high RAM is the default; L4 with high RAM also works. Start with ① in that notebook.
"""),
        ("markdown", model_links()),
        ("markdown", """## 困ったとき：モデルを読み込めない場合 / If a model cannot load

まず①でDriveに接続し直し、下のサイズ確認を実行してください。
サイズが合わない`CHECK`のファイルは、表示された保存先のファイルをGoogle Driveから削除し、③を再実行してダウンロードし直してください。上の手動ダウンロード手順も使えます。取得後は④で保存を確定します。

Reconnect Drive with ① and run the size check below. For each size-mismatched file marked `CHECK`, delete that file from the displayed Google Drive location, then rerun ③ to download it again. You can also use the manual download instructions above. After downloading, run ④ to finish saving.
"""),
        ("code", '''#@title 必要な場合だけ：モデルのサイズを確認 / Optional: check model sizes
if "MANIFEST" not in globals():
    raise RuntimeError("先に①を実行してください / Run ① first")
diagnose_sizes(MANIFEST, DRIVE_ROOT)
''')], name)


def form_source(name="form.html"):
    return (HERE / name).read_text("utf-8").replace("__UPLOAD_SCRIPT__", (HERE / "upload.js").read_text("utf-8")).replace("__DOWNLOAD_SCRIPT__", (HERE / "download.js").read_text("utf-8")).replace("__VERSION__", VERSION)


def upload_test_notebook():
    # Retained for internal upload tests; not included in the user release.
    setup = '''#@title アップロードテストを開く / Open the upload test
''' + (HERE / "upload.py").read_text("utf-8") + '''
import uuid
from google.colab import output
from IPython.display import HTML, JSON, display
if "_LTX25_UPLOAD_TEST" in globals():
    _LTX25_UPLOAD_TEST.abort_active()
_LTX25_UPLOAD_TEST = UploadManager("/content/ltx25_upload_test/uploads")
def _show_upload_test(manager, markup):
    def callback(action, values=None):
        try:
            return JSON({"ok": True, "value": manager.dispatch(action, values)})
        except Exception as exc:
            return JSON({"ok": False, "error": str(exc)})
    name = "ltx25.upload_test." + uuid.uuid4().hex
    output.register_callback(name, callback)
    html, script = markup.replace("__CALLBACK__", name).split("<script>", 1)
    display(HTML(html))
    output.eval_js(script.rsplit("</script>", 1)[0], ignore_result=True)
_show_upload_test(_LTX25_UPLOAD_TEST, ''' + repr(form_source("upload_test.html")) + ''')
'''
    return notebook([("markdown", f'''# WAVアップロード単体テスト / WAV upload test

cityedge · v{VERSION} · 日本語 / English

**ランタイムの種類はCPU（ハードウェア アクセラレータ：なし）にしてください。** GPU・モデル・Hugging Face・Google Driveへの接続は使いません。

下のセルを実行し、「約42MBのテストWAVを作って送る」を押すか、手元のWAVを選んでください。本番フォームと同じ分割アップロードを使い、送信済み容量・割合・内容照合の結果を表示します。テストWAVは無音です。

中止後は一時ファイルの削除結果を確認できます。応答が途絶えた場合は追加送信を止め、「接続を確認・一時ファイルを削除」を表示します。Colab自体が応答しない場合はセルの実行中断・ページ再読み込みを試し、復帰しなければランタイムを接続解除して削除してください。

テストファイルはColab内の一時保存です。終了時は「ランタイム → ランタイムを接続解除して削除」で終了できます。

**Select CPU (hardware accelerator: None).** This test uses no GPU, models, Hugging Face or Google Drive. Run the cell, then create the ~42 MB silent test WAV or select your own WAV. It uses the production uploader and displays acknowledged progress and source-content verification. Cancel or use the connection/cleanup button if needed. If Colab itself is unresponsive, try interrupting execution and reloading; disconnect and delete the runtime if it cannot recover. Test files are temporary; delete the runtime when finished.
'''), ("code", setup)], UPLOAD_TEST_NAME)


def gpu_notebook():
    bundle = {"ltx25_core.py": (HERE / "core.py").read_text("utf-8"),
              "ltx25_runtime.py": (HERE / "runtime.py").read_text("utf-8"),
              "ltx25_upload.py": (HERE / "upload.py").read_text("utf-8"),
              "ltx25_download.py": (HERE / "download.py").read_text("utf-8"),
              "ltx25_metrics.py": (HERE / "metrics.py").read_text("utf-8"),
              "ltx25_tiled_decode.py": (HERE / "tiled_decode.py").read_text("utf-8"),
              "ltx25_guide.py": (HERE / "guide.py").read_text("utf-8"),
              "form.html": form_source(),
              "manifest.json": json.dumps(MANIFEST, ensure_ascii=False),
              "workflow.json": (NEXT / "MV_Still_Studio" / "workflow_ltx_i2v.json").read_text("utf-8")}
    bootstrap = '''#@title ① GPU環境を起動 / Initialize GPU environment
DRIVE_ROOT = "/content/drive/MyDrive/LTX25_Colab" #@param {type:"string"}
import sys
from pathlib import Path
if "_LTX25" not in globals():
    _sources = __BUNDLE__
    _app_dir = Path("/content/ltx25_colab/app_v__APPVERSION__")
    _app_dir.mkdir(parents=True, exist_ok=True)
    for _name, _source in _sources.items():
        (_app_dir / _name).write_text(_source, encoding="utf-8")
    sys.path.insert(0, str(_app_dir))
    from ltx25_runtime import ColabApp
    _LTX25 = ColabApp(drive_root=DRIVE_ROOT)
elif str(_LTX25.drive_root) != DRIVE_ROOT:
    raise RuntimeError("保存先を変更するには新しいランタイムを使ってください / Use a new runtime to change the Drive folder")
_LTX25.initialize()
'''.replace("__APPVERSION__", VERSION.replace(".", "")).replace("__BUNDLE__", repr(bundle))
    return notebook([
        ("markdown", f"""# LTX 2.5 — 動画を作る / Create video

cityedge · v{VERSION} · 日本語 / English

CPU版でモデルの準備が済んだら、下の①から始めます。**A100・ハイメモリが初期設定です。L4・ハイメモリでも利用できます。**
保存先を変更した方は、CPU版と同じパスを指定してください。

①でT4が検出された場合は、案内を表示してランタイムを自動でリリースします。切断されたら再接続し、①を実行してください。自動で再接続はしません。L4／A100ではそのまま準備を続けます。

Start with ① after preparing the models in the CPU notebook. **A100 with high RAM is the default; L4 with high RAM also works.** Use the same Drive destination as in the CPU notebook.

If ① detects a T4, it displays a message and automatically releases that runtime. After disconnection, reconnect and run ① again. Reconnection is manual. L4/A100 runtimes continue setup normally.
"""),
        ("code", bootstrap),
        ("markdown", """## ② 動画を作る / Create a clip

①が完了したら、下のセルで生成フォームを開きます。右上で日本語／Englishを切り替えられます。

1. **I2V（開始画像）／FLF2V（開始画像＋終了画像）／T2V（画像なし）**を選びます。I2Vでは開始画像、FLF2Vでは終了画像を選択します。FLF2Vの開始画像は省略できます。
2. **音源あり／なし**を選びます。音源ありではファイルを選び、使う区間を確認します。6秒以内の音源は全体、それより長い音源は冒頭6秒を設定します。音源なしでは長さだけを指定します（初期値4秒）。
3. 必要に応じてプロンプトやサイズを調整し、**「動画を生成」**を押します。長さは1〜12秒です。音源なしの完成品は無音になります。

画像を選択すると入力欄に小さなサムネイルを表示します。音声区間のプレビューは任意です。最初の生成はモデルの読み込みに時間がかかるため、そのままお待ちください。

開始・終了の下の**「動画時間」**は終了−開始です。**「終了→開始」**で終了を開始にコピーしたら、次の終了を入力してください。Seed欄の下には直前の生成で使ったSeedを表示します（-1のランダム値にも対応）。生成動画は表示サイズだけを抑え、保存解像度は変わりません。

「保存用の名前」の横の**「自動命名」**は初期値オンです。音源名と完成区間から名前を更新します。音源なしでは、使用する開始画像名→終了画像名→`clip`の順に拡張子を除いた名前を使います。オフにすると現在の名前を保持して編集でき、再びオンにすると現在の条件で更新します。`.mp4`は自動で付きます。

FLF2Vでは、2枚の間で人物やカメラがどう動くかをプロンプトに書きます。画像はそれぞれアップロード、またはDrive内のパスで指定できます。開始画像を省略し、終了画像だけを指定すると「開始画像なし：LF2Vモードで生成」と表示され、そのまま生成できます。指定済みの開始画像は「開始画像を使わない」で外せます。初期プロンプトも、終了画像へ自然に到達する内容へ切り替わります。まず3秒程度の短いクリップから試してください。

FLF2V／LF2Vでは**「参照画像の処理前にGPUメモリを確保」**が表示され、初期値はオンです。必要な分だけモデルをRAMへ退避させるメモリ不足対策で、転送時間が増える場合があります。オフにすると通常のメモリ管理を使います。生成前に切り替えられ、ランタイムの再起動は不要です。タイル復号とは別の設定です。

時間設定の下の**「長尺モード（実験的）」**をオンにすると、最大30秒まで指定できます。長尺でも通常復号が初期設定です。メモリを節約したいときは「省メモリのタイル復号を使う」を手動でオンにしてください。長い動画ほどメモリと生成時間が必要です。長尺モードを切り替えても、入力時間とタイル復号の選択はそのまま残ります。オフに戻すと上限は12秒です。

**12秒を超える動画**は、そのエンジンで既に生成を試みていた場合、生成前にエンジンを自動で再起動します。GPU接続・フォーム・素材は維持されます。再起動中も進行状況を表示します。モデルの読み込み時間が増える場合があります。12秒以内と、新しく起動したエンジンでの最初の生成には、この再起動を入れません。

Run the cell below to open the form. Choose I2V (starting image), FLF2V (start + end images), or T2V (no image), then select whether to use source audio. With audio, select a file and review the interval: clips up to 6 seconds use the whole file; longer files default to the first 6 seconds. Without audio, set a duration (default 4 seconds); the result is silent. Adjust the prompt and size, then select **Generate video**. Duration is 1–12 seconds. Selected images show small thumbnails. Audio preview is optional. The first generation takes longer while models load.

**Video duration** shows end minus start. **End → Start** copies end into start; then enter the next end. **Previous seed** shows the actual seed of the last completed inference, including random seeds. Video display is capped without changing saved resolution.

For FLF2V, select the ending image and optionally a starting image, then describe the subject and camera movement. Upload each image or enter its Drive path. Leaving the starting image blank displays “No starting image: generating in LF2V mode”; you can generate directly. Use “Use no starting image” to clear a previous selection. The default prompt also changes to describe motion toward the ending image. Start with short clips of about 3 seconds.

For FLF2V/LF2V, **Reserve GPU memory before processing reference images** is on by default. It offloads the required model weights to RAM to reduce memory pressure; transfers may add time. Turn it off to use standard memory management. Change it before generating without restarting the runtime. It is separate from tiled decoding.

**Auto name**, next to Output name, is on by default. Names follow the audio filename and output interval. Without audio, the prefix uses the active starting image name, then the ending image name, then `clip`, without the extension. Turn it off to retain and edit the current name; turn it on again to apply the current selection. `.mp4` is added automatically.

Enable **Long-clip mode (experimental)** below the duration controls for up to 30 seconds. Ordinary decoding remains the default. Enable **Use memory-saving tiled decoding** manually when needed. Longer clips need more memory and generation time. Switching long-clip mode preserves the entered duration and your tiled-decoding choice; disabling it restores the 12-second limit.

For **clips over 12 seconds**, the engine automatically restarts before generation if it has already attempted a generation. Your GPU connection, form and inputs are kept, and progress remains visible. Model loading may take longer. Clips up to 12 seconds and the first generation on a newly started engine skip this restart.
"""),
        ("code", '''#@title {display-mode: "form"}
if "_LTX25" not in globals() or not _LTX25.ready:
    raise RuntimeError("先に①を実行してください / Run ① first")
_LTX25.show()
'''),
        ("markdown", """## 保存・終了 / Save and finish

生成に成功すると、MP4・使用した素材・設定・ZIPを **`マイドライブ / LTX25_Colab / output /`** へ自動保存します。フォームからMP4やZIPをPCに取得することもできます。

MP4を先に保存し、その後で素材・設定・ZIPを保存します。素材やZIPで失敗しても、完成したMP4を取得できます。**「素材・ZIP作成／Drive保存を再試行」**で未完了の処理を再開できます。
大きい動画のプレビューは**「プレビューを読み込む・再試行」**を押してください。取得中は進捗を表示し、中止できます。256MiBを超えるファイルはDriveから取得してください。工程別の時間とメモリの観測値はフォームと`performance.json`で確認できます。

素材として保存するのは、動画サイズに調整した使用画像と、選択区間の音声です。FLF2Vは開始・終了の2枚、LF2Vは終了画像だけを保存します。アップロードした元画像・音源全体を保管したい場合は、別途保存してください。生成途中で失敗した場合、その回の素材は自動保存されません。

終了するときはフォームの**「Drive保存を確定して終了」**を押し、完了表示の後でColabの**「ランタイム → ランタイムを接続解除して削除」**を選んでください。

続けて制作するときにRAMの使用量が気になる場合は、**「エンジンを再起動」**を使えます。生成・プレビュー・アップロード・取得・Drive保存中や、保存が未完了の間は押せません。GPU接続・入力内容・素材・生成済み動画は残ります。次の生成ではモデルを読み込み直します。再起動直後の長尺生成では、追加の自動再起動は行いません。
保存エラーの場合は、まず再試行してください。再保存できない場合はMP4と作成済みのZIPをPCに取得して保管し、Colabのランタイム操作で終了します。未完了の保存がある間は、フォームの終了ボタンは使えません。

Successful generations automatically save the MP4, prepared inputs, settings and ZIP to **My Drive / LTX25_Colab / output /**. You can also download the MP4 or ZIP from the form. Saved inputs are the resized images actually used (both for FLF2V, only the ending image for LF2V) and selected audio interval; keep original files separately if needed. A failed generation does not automatically save that run's prepared inputs.

The MP4 is saved first, then inputs, settings and ZIP. The completed MP4 remains available if later work fails; use **Retry inputs / ZIP / Drive save** to resume unfinished work. Select **Load / retry preview** for larger videos. Downloads show progress and can be cancelled; use Drive for files over 256 MiB. Stage timing and sampled memory usage appear in the form and `performance.json`.

Select **Finish and save to Drive**, wait for completion, then choose **Runtime → Disconnect and delete runtime** in Colab. Retry failed saves first. If retrying also fails, download the MP4 and any completed ZIP before ending the runtime. The form's Finish button remains blocked while saving is incomplete.

Use **Restart engine** between generations when you want to release engine memory. It is disabled during generation, preview preparation, uploads, downloads and saving, and while a save is incomplete. Your GPU connection, form values, inputs and completed videos remain. Models reload on the next generation. A long clip immediately after a manual restart skips the automatic restart.
""")], GPU_NAME, gpu=True)


def build():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, data in ((CPU_NAME, cpu_notebook()), (GPU_NAME, gpu_notebook())):
        (OUTPUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    documents = ("README_JA_EN.md", "CHANGELOG_JA_EN.md", "TECHNICAL_NOTES_JA_EN.md")
    for name in documents:
        shutil.copyfile(HERE / name, OUTPUT / name)
    shutil.copyfile(HERE / "manifest.json", OUTPUT / "model_manifest.json")
    (OUTPUT / "MODEL_DOWNLOADS.md").write_text(model_links(), encoding="utf-8")
    batch = (HERE / "bonus" / BONUS_NAME).read_text("utf-8")
    (OUTPUT / BONUS_NAME).write_bytes(batch.replace("\n", "\r\n").encode("utf-8"))
    shutil.copyfile(HERE / "bonus" / "README_JA_EN.md", OUTPUT / BONUS_README)
    names = [CPU_NAME, GPU_NAME, BONUS_NAME, BONUS_README, *documents, "model_manifest.json", "MODEL_DOWNLOADS.md"]
    (OUTPUT / "SHA256SUMS.txt").write_text("".join(hashlib.sha256((OUTPUT / name).read_bytes()).hexdigest() + "  " + name + "\n" for name in names), encoding="utf-8")
    with zipfile.ZipFile(ARCHIVE_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in [*names, "SHA256SUMS.txt"]:
            archive.write(OUTPUT / name, name)
    print(ARCHIVE_PATH)
    return ARCHIVE_PATH


if __name__ == "__main__":
    build()
