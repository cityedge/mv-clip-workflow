# MV Clip Workflow @VERSION@

**まず [ユーザーガイド](manual.html) をブラウザーで開いてください。** ZIPをすべて展開すると、ガイドの各ボタンから同梱ファイルを開けます。目次の検索と日英切り替えが使えます。

1. `mv-clip-workflow.zip` で企画・字幕・画像を作ります。
2. `MV_Clip_Prep.html` をデスクトップのChromeまたはEdgeで開きます。確認した素材を移動するため、最初の試用にはコピーを使ってください。
3. ColabのCPUで `01_MV_Clip_Downloader_CPU.ipynb` を実行してモデルを準備します。
4. 作品フォルダーを `マイドライブ/LTX25_Colab/` に置き、GPUで `02_MV_Clip_Generator_GPU.ipynb` を実行します。
5. Windows版は別ZIP `MV_Clip_Generator_Local_Windows_@VERSION@.zip` です。ローカル生成では3と4の代わりに、Windows版の `README_JA_EN.md` に沿って環境を構築し、`Start_MV_Clip_Generator.cmd` で起動してPrepの作品を直接開きます。

`examples/` は人物参照あり・なしのJSON見本です。メディアとモデルは含みません。旧版をお使いの方は[主な変更点と移行方法](CHANGELOG.md)をご覧ください。

**生成後の編集**　<a href="https://cityedge.github.io/mv-clip-studio-web/" target="_blank" rel="noopener noreferrer">MV Clip Studio Web</a> は、MV Clip Prepの企画（`project.json`）に沿って生成したクリップを曲に合わせて並べ、1曲のMVに仕上げるブラウザーアプリです。リンク先からユーザーマニュアルも開けます。

## English

Extract the entire ZIP and open [User guide](manual.html#en) in your browser. Plan in chat, prepare working copies of your media in Prep, set up models on CPU with 01 and generate on GPU with 02. The separate Windows generator opens the same prepared projects locally. JSON examples include plans with and without video portraits.

**Editing your clips**　<a href="https://cityedge.github.io/mv-clip-studio-web/" target="_blank" rel="noopener noreferrer">MV Clip Studio Web</a> is a browser editor that uses your MV Clip Prep plan (`project.json`) to arrange generated clips in time with the song. You can open the editor’s user manual on the same site.

Plugin @PLUGIN@ · Downloader / Generator @ENGINE@
