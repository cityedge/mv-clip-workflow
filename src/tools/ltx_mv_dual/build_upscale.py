"""Build a single Colab notebook with the same EfRLFN graph and MP4 path as the local test."""
import ast
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = '12_Upscale_EfRLFN_GPU_Trial.ipynb'
OUTPUT = HERE.parents[2]/'output'/'ltx-mv-dual'/'Colab_EfRLFN_Trial_v0.2.0'/NAME

INTRO = """# MV Clip 12　EfRLFN　·　GPU試験 / GPU trial　v0.2.0

**① → ② で作品・動画・出力を選択 → ③ で開始**　標準はフルHD（4倍モデル）。L4推奨。11やCPUノートの実行は不要です。
**① Setup → ② Choose clips and output → ③ Run**　Full HD via 4× is the default. L4 recommended. No prior notebook required.

入力は `マイドライブ/LTX25_Colab/作品/renders/` の24 fps MP4です。元動画と音声を保持し、作品の `upscaled/EfRLFN_方式/実行日時-ID/` に同じ名前のMP4と `timings.csv` を保存します。
Reads 24 fps MP4s in each project's `renders/`. Originals stay intact. Outputs retain the original audio and filename under `upscaled/EfRLFN_mode/run-ID/` alongside timings.

**セルを順番に個別実行してください。** 作業終了時は⑤で保存を確定し、ランタイムを削除してください。
Run cells individually. Finish with ⑤, then disconnect and delete the runtime.
"""

SETUP = '''#@title ① Drive接続とモデル準備 / Connect Drive and load EfRLFN
LANGUAGE = "日本語" #@param ["日本語", "English"]
DRIVE_ROOT = "/content/drive/MyDrive/LTX25_Colab" #@param {type:"string"}
from google.colab import drive
_sr_ready = False
_sr_picker = None
_sr_results = []
_sr_models = {}
_sr_history = {}
# __RUNTIME__

if not torch.cuda.is_available():
    raise RuntimeError(tr('ランタイムのタイプをGPUに変更してください。','Choose a GPU runtime.'))
if not all(shutil.which(name) for name in ('ffmpeg', 'ffprobe')):
    raise RuntimeError('FFmpeg / ffprobe required')
drive.mount('/content/drive')
_sr_root = Path(DRIVE_ROOT.strip().strip('"')).expanduser()
if not _sr_root.is_dir():
    raise FileNotFoundError(_sr_root)
_sr_cache = Path('/content/mv_clip_12_efrlfn')
_sr_start = time.perf_counter()
for _sr_scale, _sr_key in MODEL_KEYS.items():
    try:
        prepare_weights(_sr_root, _sr_cache, _sr_scale)
    except RuntimeError as _sr_error:
        print(tr(f'×{_sr_scale} は利用できません。', f'×{_sr_scale} unavailable.'), _sr_error)
        continue
    _sr_models[_sr_scale] = Scaler(_sr_key, _sr_cache)
if not _sr_models:
    raise RuntimeError(tr('モデルを準備できません。上記の案内を確認してください。',
                          'No models available. Check the instructions above.'))
_sr_setup_s = time.perf_counter() - _sr_start
_sr_ready = True
print(tr('準備完了　②へ', 'Ready for ②'), '·', torch.cuda.get_device_name(),
      '· EfRLFN', ' / '.join(f'×{k}' for k in _sr_models), f'· {_sr_setup_s:.2f} s', '·', _sr_root)
'''

PICK = '''#@title ② 作品・テイク・出力を選択 / Select clips and output
#@markdown 横・縦は中央を16:9・9:16に調整。正方形は切り取らずフルHDで1440×1440、WQHDで1920×1920。元解像度の2倍は全画面を保持します。
#@markdown Full HD and WQHD center-crop to 16:9 or 9:16. Square keeps the full frame at 1440×1440 or 1920×1920 respectively. Native 2× preserves the full frame.
if not globals().get('_sr_ready'):
    raise RuntimeError('①を実行してください / Run ① first')
if _sr_picker is not None:
    _sr_picker.panel.close()
_sr_picker = None
_sr_picker = Picker(_sr_root, _sr_models)
display(_sr_picker.panel)
print(tr('出力を変えて③を再実行できます。②を再実行すると一覧を更新し、選択が初期化されます。',
         'Change Output and rerun ③. Rerunning ② refreshes the list and resets selections.'))
'''

RUN = '''#@title ③ 選んだ設定でアップスケール / Upscale selection
if not globals().get('_sr_ready') or globals().get('_sr_picker') is None:
    raise RuntimeError('①と②を実行してください / Run ① and ② first')
_sr_selection = _sr_picker.selection()
_sr_mode = _sr_picker.mode.value
_sr_results = []
run_trial(_sr_selection, _sr_models[MODES[_sr_mode][0]], _sr_cache, _sr_results,
          _sr_setup_s, _sr_mode, _sr_history)
'''

COMPARE = '''#@title ④ 任意　左右で比較（最大4秒・無音） / Optional A/B preview (up to 4 s, silent)
#@markdown 通常は元映像と直近の出力を比較。フルHDの両方式で同じテイクを処理したら、オンで左に2倍、右に4倍を表示します。
#@markdown Default is original vs latest output. After both Full HD runs, check to compare 2× (left) with 4× (right).
COMPARE_FHD = False #@param {type:"boolean"}
#@markdown ③の処理順で1から指定。0は最後の動画です。 / Clip number from ③, starting at 1. Zero selects the last clip.
CLIP_NUMBER = 1 #@param {type:"integer"}
START_SECONDS = 0 #@param {type:"number"}
#@markdown 見たい範囲を指定。左上は 0, 0、中央は 50, 50。 / Select the crop. Top left 0, 0. Center 50, 50.
X_PERCENT = 50 #@param {type:"slider", min:0, max:100, step:1}
Y_PERCENT = 50 #@param {type:"slider", min:0, max:100, step:1}
if not globals().get('_sr_results'):
    raise RuntimeError('③を実行してください / Run ③ first')
if not 0 <= CLIP_NUMBER <= len(_sr_results):
    raise ValueError(f'CLIP_NUMBER 0 – {len(_sr_results)}')
compare_video(_sr_results[CLIP_NUMBER-1], _sr_cache, START_SECONDS, X_PERCENT, Y_PERCENT,
              _sr_history, COMPARE_FHD)
'''

FINISH = '''#@title ⑤ 作業終了時のみ　Driveへの保存を確定 / Finish saving and unmount
FINISH = False #@param {type:"boolean"}
if FINISH:
    from google.colab import drive
    drive.flush_and_unmount()
    _sr_ready = False
    _sr_picker = None
    _sr_results = []
    _sr_models = {}
    _sr_history = {}
    print('保存完了。「ランタイム → ランタイムを接続解除して削除」を実行してください。')
    print('Saved. Choose Runtime → Disconnect and delete runtime.')
else:
    print('終了時は FINISH をオンにして⑤を実行 / Check FINISH and run ⑤ when done.')
'''

NOTES = """## 試験メモ / Test notes

| 出力 / Output | モデル / Model | 横動画 / Landscape | 保存フォルダー / Folder |
|---|---|---|---|
| フルHD（標準） / Full HD (default) | ×4 | 1920×1080 | EfRLFN_FHD_x4 |
| WQHD | ×4 | 2560×1440 | EfRLFN_WQHD_x4 |
| 元解像度の2倍 / Native 2× | ×2 | 896×512 → 1792×1024 | EfRLFN_x2 |
| フルHD（比較用） / Full HD (comparison) | ×2 | 1920×1080 | EfRLFN_FHD_x2 |

- フルHD・WQHDは推論後にGPUでサイズを整えます。896×512では元映像換算で上下4画素ずつ切り取ります。縦動画は縦横が逆になります。正方形は全画面を保持します。中間MP4は作りません。
  Full HD and WQHD resize on GPU after inference. A 896×512 input loses four source pixels at the top and bottom. Portrait dimensions are reversed. Square inputs retain the full frame. No intermediate MP4 is saved.
- ④のフルHD比較は同じランタイムの①実行後に保存した動画を使います。②の出力欄だけを切り替え、③を2回実行してください。①を再実行すると比較履歴がリセットされます。
  For a Full HD A/B test, run ③ once per Full HD option with the same take. Rerunning ① clears the preview history.
- ②を再実行すると一覧を更新します。全カット処理では `project.json` の順で、カットごとに最大のテイク番号を採用します。未生成のカットと、カットを特定できないファイルは省きます。同一番号は更新が新しい方を優先します。
  Rerun ② to refresh. Batch uses project order and the highest take per cut, breaking ties by modified time. Missing cuts and unrecognized files are skipped.
- ③は実行ごとに新しいフォルダーに保存します。③の合計には準備運転、読込・検査・保存を含み、①と⑤を除きます。`process_s` はデコードからMP4出力まで、`drive_in_s` と `drive_out_s` はDriveマウントとのコピー時間です。`setup_s_run` は①のモデル準備時間で、行ごとの加算は不要です。ピークはPyTorchの割り当て、RAMは各動画保存後のPythonプロセスの使用量です。
  Each run gets a new folder. Step ③ includes warmup, file copies and checks. The CSV separates processing from mounted Drive I/O. Count setup once. GPU peak is PyTorch allocation. RAM is Python RSS after each clip.
- [EfRLFN](https://github.com/EvgeneyBogatyrev/EfRLFN) の[4倍モデル](https://drive.google.com/file/d/1vJgrsz62IAMeS9i2ChDhQGO6UO1ZUXhr/view)と[2倍モデル](https://drive.google.com/file/d/1VeoW94hN1X-8kxGXQSyR53YzRqF1htKQ/view)を一時ディスクに取得し、SHA-256を照合します。失敗した場合は `LTX25_Colab/models/upscale_models/` に `EfRLFN-4x-model.pt` または `EfRLFN-x2.pt` として保存して①を再実行してください。
  Both checkpoints download to temporary disk and are SHA-256 checked. If a download fails, save that file with the name above in the model folder and rerun ①.
"""

LICENSE = """MIT License

Copyright (c) 2026 MSU Graphics & Media Lab

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""


def runtime():
    # Keep one implementation of model inference, audio checks and video encoding.
    video = (HERE/'upscale_trial.py').read_text(encoding='utf-8')
    funcs = {node.name: ast.get_source_segment(video, node) for node in ast.parse(video).body
             if isinstance(node, ast.FunctionDef)}
    src = (HERE/'upscale_colab.py').read_text(encoding='utf-8')
    src = src.replace('from upscale_models import Scaler, WEIGHTS',
                      (HERE/'upscale_models.py').read_text(encoding='utf-8'))
    return src.replace('from upscale_trial import probe, process', funcs['probe']+'\n\n'+funcs['process'])


def notebook():
    cells = []
    for key, kind, text in [
        ('overview','markdown',INTRO),
        ('setup','code',SETUP.replace('# __RUNTIME__',runtime())),
        ('picker','code',PICK), ('run','code',RUN), ('compare','code',COMPARE),
        ('finish','code',FINISH), ('notes','markdown',NOTES+'\n```text\n'+LICENSE+'\n```\n')
    ]:
        cell = dict(id=key, cell_type=kind, metadata={'id':key}, source=text.splitlines(True))
        if kind == 'code':
            compile(text, key, 'exec')
            cell['metadata']['cellView'] = 'form'
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    return dict(nbformat=4, nbformat_minor=5, cells=cells, metadata=dict(
        accelerator='GPU', colab=dict(name=NAME, gpuType='L4', provenance=[], collapsed_sections=['notes']),
        kernelspec=dict(name='python3', display_name='Python 3'), language_info=dict(name='python')))


def build():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(notebook(), ensure_ascii=False, indent=1)+'\n', encoding='utf-8')
    print(OUTPUT)


if __name__ == '__main__':
    build()
