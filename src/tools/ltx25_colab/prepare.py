"""Create Drive folders for either acquisition route; trust existing model files."""
import html
import os
from pathlib import Path
import re


def drive_folder_url(path):
    """Best effort: mounted Drive metadata, without a second auth flow or API call.

    The Drive mount's user.drive.id attribute is not a guaranteed public API.
    New folders may not have an ID until synced; failure only hides this link.
    """
    try:
        folder_id = os.getxattr(str(path), "user.drive.id").decode("ascii").strip()
    except (AttributeError, OSError, UnicodeError):
        return None
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", folder_id) or folder_id.startswith("local-"):
        return None
    return "https://drive.google.com/drive/folders/" + folder_id


def folder_panel_html(manifest, drive_root):
    root = Path(drive_root) / "models"
    try:
        browser_path = "マイドライブ / My Drive / " + " / ".join(root.relative_to(Path("/content/drive/MyDrive")).parts)
    except ValueError:
        browser_path = str(root)
    def anchor(url, label):
        return f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{html.escape(label)}</a>'
    rows = []
    for folder in dict.fromkeys(spec["folder"] for spec in manifest["files"]):
        url = drive_folder_url(root / folder)
        link = anchor(url, "フォルダーを開く / Open folder") if url else "パスを参照 / Follow the path"
        models = []
        for spec in manifest["files"]:
            if spec["folder"] == folder:
                models.append(html.escape(spec["name"]))
        rows.append(f'<tr><td><b>{html.escape(folder)}</b><br>{link}</td><td>{"<br>".join(models)}</td></tr>')
    root_url = drive_folder_url(root)
    open_root = anchor(root_url, "modelsフォルダーを開く / Open models folder") if root_url else ""
    return '''<style>
    .ltx25-folders{color-scheme:dark;background:#12151c;color:#e9edf5;padding:20px;border:1px solid #465269;border-radius:12px;font:14px/1.6 system-ui;max-width:1050px}
    .ltx25-folders a{color:#a8e5d0}.ltx25-folders p{margin:10px 0}.ltx25-folders code{overflow-wrap:anywhere;color:#c8d1e1}
    .ltx25-folders table{width:100%;border-collapse:collapse;table-layout:fixed}.ltx25-folders th,.ltx25-folders td{border-bottom:1px solid #465269;padding:12px 8px;text-align:left;vertical-align:top;overflow-wrap:anywhere}.ltx25-folders th:first-child{width:31%}
    </style><div class="ltx25-folders"><strong>保存フォルダーを用意しました / Model folders are ready</strong>''' + f'''
    <p><code>{html.escape(browser_path)}</code><br><small>Colab: <code>{html.escape(str(root))}</code></small></p>
    <p>{open_root}　{anchor('https://drive.google.com/drive/my-drive', 'マイドライブを開く / Open My Drive')}</p>
    <table><thead><tr><th>保存先 / Destination</th><th>ここに保存するファイル / Files stored here</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
    <p>直接リンクが表示されない場合は、マイドライブから上のパスを開いてください。作成直後は少し待って①を再実行するとリンクが出る場合があります。<br>If a direct link is unavailable, follow the path from My Drive. Rerunning ① after a short wait may reveal newly synced folder links.</p>
    <p>次は②のモデルページでライセンスを確認してください。<br>Next, open the model page in ② and review the license.</p></div>'''


def show_folder_panel(manifest, drive_root):
    markup = folder_panel_html(manifest, drive_root)
    try:
        from IPython.display import HTML, display
    except ImportError:
        return
    display(HTML(markup))


def prepare_folders(manifest, drive_root):
    from google.colab import drive
    drive.mount("/content/drive")
    root = Path(drive_root) / "models"
    for folder in dict.fromkeys(spec["folder"] for spec in manifest["files"]):
        (root / folder).mkdir(parents=True, exist_ok=True)
        print("READY / 作成・確認: " + str(root / folder))
    show_folder_panel(manifest, drive_root)
    return root


def check_models(manifest, drive_root):
    root = Path(drive_root) / "models"
    remaining = []
    for spec in manifest["files"]:
        path = root / spec["folder"] / spec["name"]
        found = path.is_file()
        print(("OK / あり: " if found else "MISSING / 未配置: ") + str(path))
        if not found:
            remaining.append(path)
    if remaining:
        print("③で不足分を取得するか、後半の手動ダウンロード手順で配置し、④を再実行してください / Download missing files with ③ or follow the manual instructions below, then rerun ④.")
    else:
        print("5ファイルが揃っています / All five model files are present.")
    return not remaining
