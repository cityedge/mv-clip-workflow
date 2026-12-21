## 使い方 / How to use

- 最初は **LTX 2.5** か **LTX 2.3** のどちらか、または両方を行ごと選びます。人物参照のモデルとノードも同時に選択されます。顔補修は必要に応じて選びます。
- ボーカル分離・EfRLFN・LiveActionSR Quality（計約86 MB）の不足分は標準で選択されます。緑の ✓ は配置済みで再取得しません。
- **旧版からの更新**　EfRLFNとボーカル分離が配置済みなら、追加は `quality.safetensors`（約192 KB）だけです。LTXを選び直す必要はありません。「選択分を取得」→「保存を確定して終了」と進み、更新したGPU版で②を実行してください。
- 11で使える状態にするには、各機能の行が「配置済み」になるまで必要なファイルを揃えてください。全機能で約99.42 GB、最大ファイルを取得する場合はColabの一時ディスクに約23 GBの空きが必要です。Driveには作品用の空きも残してください。
- LTX 2.5本体の不足分を選んだ場合だけ、Hugging Faceでの同意確認とブラウザー承認があります。コードの横の「クリップボードにコピー」を押し、「Hugging Face で承認する」を開いて、求められたら貼り付けます。同意と承認は同じアカウントを使います。トークンを入力する必要はありません。
- 保存先は `マイドライブ/LTX25_Colab/models/` です。従来の01・03・06・08で取得済みのファイルを利用できます。再確認ではファイルサイズと小さな補助ファイルのSHA-256を確認します。新規取得時はLTX 2.5本体をサイズで確認し、それ以外はSHA-256も照合します。
- 一部の取得に失敗しても、ほかのファイルの取得はできる限り続けます。▾ で保存先を開示し、↗ から手動取得もできます。表示された相対パスのとおりに `models` 内に置き「再確認」を押します。不一致時は既存ファイルを退避してから再確認してください。
- 取得中はファイルごとに「ダウンロード」と「Driveにコピー」の進み具合を表示します。下部の「あと」はコピーが済んでいないファイルの合計で、1件ずつ減ります。中断後はセルを再実行してください。保存済みのファイルは引き継ぎ、途中だったファイルは最初から取得します。
- 終了時は「保存を確定して終了」を押します。Driveの同期と接続解除を待つ間、バーが動き、経過時間とColabの最終応答時刻が表示されます。同期の完了率は取得できません。**「保存完了」が表示されてから** CPUランタイムを削除します。次にGPU版11の①で、揃えたエンジンと必要なら顔補修を選びます。
- GPU版11で制作中でも、別のCPUランタイムを確保できれば10で不足分を追加できます。保存先は11と同じにし、使用中のファイルは移動・置換しないでください。10で「保存完了」を確認し、11の生成・保存が終わってから11の①→②を再実行します。

### English

Select one or both LTX engines. Select the whole row for person reference assets. Face repair is optional. Missing Demucs, EfRLFN and LiveActionSR weights are automatically selected (~86 MB total). A green ✓ means the file is already present.

**Upgrading**　If Demucs and EfRLFN are installed, only `quality.safetensors` (~192 KB) needs adding. Leave LTX unselected. Click Download selected, then Finish and save. Run ② in the updated GPU notebook.

All features together need about 99.42 GB on Drive, plus room for projects. Allow 23 GB of temporary CPU runtime space for the largest download.

Only missing LTX 2.5 base weights require browser approval. Click **Copy to clipboard** next to the code, open **Approve on Hugging Face**, and paste the code if asked. Use the account that accepted the terms. No token entry is necessary.

The destination is `My Drive/LTX25_Colab/models/`. Existing files from 01, 03, 06 and 08 are reused. Rescan checks sizes and hashes small support files. New downloads are checked by size for the LTX 2.5 base weights and also by SHA-256 for all other files.

Separate bars show the download and Drive copy for each file. The remaining size drops after each copy finishes. After an interruption, rerun the cell. Completed files are kept. Partial files restart from zero. Other downloads can continue after individual failures. Expand ▾ to see relative paths and use ↗ for manual downloads. Move mismatched files aside, then Rescan.

Select **Finish and save**. While Drive syncs and disconnects, the panel shows an animated bar, elapsed time and the time of the last response from Colab. A sync percentage is unavailable. Wait for **Saved and disconnected** before deleting the CPU runtime. In step ① of GPU notebook 11 select only fully prepared engines and optional repair.

If a separate CPU runtime is available, you can add missing files here while GPU 11 is working. Use the same Drive folder and leave existing files in place. Wait for confirmation in 10 and for generation and saves to finish in 11. Then rerun ① and ② in 11.

### 配布元と利用条件 / Sources and terms

取得前に各配布元の利用条件を確認してください。 / Review the terms at each source before downloading.

- [LTX 2.5](https://huggingface.co/Lightricks/LTX-2.5) · [MSR V2](https://huggingface.co/LiconStudio/LTX-2.5-Multiple-Subject-Reference) · [MSR nodes](https://github.com/liconstudio/ComfyUI-LTX2.5-MSR)
- [LTX 2.3](https://huggingface.co/Lightricks/LTX-2.3) · [Kijai](https://huggingface.co/Kijai/LTX2.3_comfy) · [Stick9190](https://huggingface.co/Stick9190/gemma-3-12b-it-int8-convrot) · [Gemma terms](https://ai.google.dev/gemma/terms)
- [Best Face ID](https://huggingface.co/Alissonerdx/LTX-Best-Face-ID) · [Studio nodes](https://github.com/cityedge/mv-still-studio/tree/2ee32fe88aa4a6bcaa4051079bebefac35999b5e/src/MV_Still_Studio/comfy_nodes/mv_studio_best_face_id) · [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
- [Qwen Image 2.1 Turbo](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) · [LTXVideo](https://github.com/Lightricks/ComfyUI-LTXVideo/tree/ced6bad92b82f90028e1e1fd5a37527302550fc5) · [Face Fix](https://github.com/vrgamegirl19/VRGDG_CustomNodePack/tree/b00d2f64268a9aba6ec39d1fc4efce302df3b3c8)
- [Demucs](https://github.com/facebookresearch/demucs) · [EfRLFN](https://github.com/EvgeneyBogatyrev/EfRLFN) · [LiveActionSR Quality](https://huggingface.co/PianoNic/LiveActionSR-2x)
