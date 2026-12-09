"""Notebook controller; credentials live only in an isolated temporary runtime."""
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

HUB_VERSION = "2.5.0"
RUNTIME_ROOT = Path("/content/ltx25_browser_auth_v1")
MODEL_PAGE = "https://huggingface.co/Lightricks/LTX-2.5"
ERRORS = {
    "local_space": "Colab内の一時ディスク容量が不足しています。1モデル分（最大約22GB）以上の空きを確保してください / Insufficient Colab disk space. Free room for one model (up to about 22 GB).",
    "options": "修復するときはAUTH_ONLYをオフにしてください / Turn AUTH_ONLY off to repair a model.",
    "download_size": "取得したファイルのサイズが不足・不一致です。完了扱いにはしていません。③を再実行してください / Download size mismatch. Not marked complete; rerun ③.",
    "copy_size": "Driveへコピーしたファイルのサイズが一致しません。保存完了ではありません。Drive容量・接続を確認してください / Drive copy size mismatch. Saving has not completed; check Drive space and connection.",
    "setup": "認証環境を準備できませんでした。新しいCPUランタイムで再実行してください / Could not prepare authentication; retry in a fresh CPU runtime.",
    "version": "認証ライブラリの版が異なります。新しいCPUランタイムを使ってください / Authentication library version mismatch; use a fresh CPU runtime.",
    "auth": "ブラウザ認証を完了できませんでした。診断情報を確認し、③を再実行してください / Browser authentication did not complete. Check the diagnostic details, then rerun ③.",
    "auth_request": "承認リンクの取得前に停止しました。まだブラウザの承認待ちには進んでいません。診断情報を確認してください / Stopped before obtaining the approval link; browser approval has not started. Check the diagnostic details.",
    "auth_response": "認証サーバーのリンク・コードを処理できませんでした。診断情報をお知らせください / Could not process the approval link or code. Please share the diagnostic details.",
    "access": "モデルへのアクセスを確認できません。LTX-2.5トップページで同じアカウントのライセンス・アクセス条件への同意を確認し、③を再実行してください。接続状態も確認してください / Model access check failed. Accept the terms on the LTX-2.5 page with the same account, check the connection, then rerun ③.",
    "download": "取得が中断しました。Driveの空き容量・接続状態・モデルへのアクセスを確認して③を再実行してください。既存ファイルは再利用します / Download interrupted. Check Drive space, connection and model access, then rerun ③. Existing files are reused.",
    "cancelled": "中止しました。③を再実行すると新しい認証から続行できます / Cancelled. Rerun ③ to continue with fresh browser approval.",
}


def failure_message(event):
    event = event or {}
    message = ERRORS.get(event.get("stage"), ERRORS["download"])
    details = []
    for key in ("actual_bytes", "expected_bytes"):
        value = event.get(key)
        if type(value) is int and value >= 0:
            details.append(key + "=" + str(value))
    name = event.get("exception", "")
    if isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", name):
        details.append("exception=" + name)
    status = event.get("http_status")
    if isinstance(status, int) and 100 <= status <= 599:
        details.append("HTTP=" + str(status))
    code = event.get("oauth_error")
    if code in ("access_denied", "expired_token", "invalid_client", "unauthorized_client", "invalid_grant", "invalid_request"):
        details.append("OAuth=" + code)
    if details:
        message += "\n診断 / Diagnostics: " + ", ".join(details)
    return message


def isolated_environment(auth_dir):
    # Changes apply only to the child process. Existing notebook secrets and
    # Hugging Face configuration are neither requested nor overwritten.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("HF_", "HUGGING_FACE_", "HUGGINGFACE_"))}
    home = Path(auth_dir)
    env.update(HF_HOME=str(home), HF_TOKEN_PATH=str(home / "token"),
               HF_HUB_CACHE=str(home / "hub"), HF_XET_CACHE=str(home / "xet"),
               HF_ENDPOINT="https://huggingface.co", HF_HUB_DISABLE_TELEMETRY="1",
               HF_HUB_VERBOSITY="error", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    return env


def license_panel():
    return f'''<div style="background:#12151c;color:#e9edf5;padding:20px;margin-bottom:16px;border:1px solid #465269;border-radius:12px;font:15px/1.7 system-ui">
    <strong style="color:#f1f5ff">最初に：モデルのライセンスに同意 / First: accept the model terms</strong>
    <p>下のリンクからHugging Faceにログインし、LTX-2.5のライセンス・アクセス条件を確認して同意してください。<br>Open the link, sign in to Hugging Face, then review and accept the LTX-2.5 license and access conditions.</p>
    <p><a style="display:inline-block;color:#a8e5d0;border:1px solid #658e83;border-radius:8px;padding:10px 16px;text-decoration:underline" href="{MODEL_PAGE}" target="_blank" rel="noopener noreferrer">LTX-2.5トップページを開く / Open LTX-2.5 model page ↗</a></p>
    <p>同意後、③の <b>LICENSE_CONFIRMED（モデルページで同意済み）</b> をオンにして実行してください。同意済みなら、再度同意する必要はありません。<br>After accepting, enable <b>LICENSE_CONFIRMED</b> in ③ and run it. If already accepted, no repeat agreement is needed.</p>
    <p>続いて表示される認証ページでも、同じアカウントを使います。<br>Use the same account on the browser approval page that follows.</p></div>'''


def auth_panel(url, code=""):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in ("huggingface.co", "hf.co") or parsed.username:
        raise ValueError("Unexpected approval URL")
    if code and not re.fullmatch(r"[A-Za-z0-9-]{3,40}", code):
        raise ValueError("Unexpected approval code")
    return f'''<div style="background:#12151c;color:#e9edf5;padding:20px;border:1px solid #465269;border-radius:12px;font:15px/1.7 system-ui">
    <strong style="color:#f1f5ff">ブラウザでHugging Faceにログインして承認 / Approve in your browser</strong>
    <p><a style="color:#a8e5d0" href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">認証ページを開く / Open approval page</a></p>
    <p>確認コード / Code: <b style="font-size:24px;letter-spacing:.15em">{html.escape(code)}</b></p>
    <p>LTX-2.5の利用条件に同意したアカウントで承認してください。コードを求められたら上の値を入力します。<br>Use the account that accepted the LTX-2.5 terms. Enter this code if requested.</p>
    <p>このセルは承認を待っています。ブラウザで承認すると自動で続きます。<br>This cell waits for approval and continues automatically.</p></div>'''


def ensure_sdk(root):
    sdk = root / ("sdk_hf_" + HUB_VERSION.replace(".", "_"))
    check_code = "import sys; sys.path.insert(0, sys.argv[1]); import huggingface_hub; print(huggingface_hub.__version__)"
    check = subprocess.run([sys.executable, "-I", "-c", check_code, str(sdk)], capture_output=True, text=True)
    if not (sdk / "huggingface_hub").is_dir() or check.returncode or check.stdout.strip() != HUB_VERSION:
        print("認証用の環境を準備しています / Preparing browser authentication", flush=True)
        result = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q",
                                 "--upgrade", "--target", str(sdk), "huggingface_hub==" + HUB_VERSION], capture_output=True)
        if result.returncode:
            raise RuntimeError(ERRORS["setup"])
    return sdk


def run_worker(python, worker, manifest_path, model_root, root, auth_only, handle, *, sdk=None, repair_text=False):
    """Terminate the child before deleting its private auth cache, even on Stop."""
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="auth-", dir=root) as auth_dir:
        command = [str(python), "-I", "-u", str(worker), "--manifest", str(manifest_path), "--models", str(model_root)]
        if sdk:
            command.extend(["--sdk", str(sdk)])
        if auth_only:
            command.append("--auth-only")
        if repair_text:
            command.append("--repair-text")
        proc = None
        success = False
        failure = None
        partials = []
        try:
            proc = subprocess.Popen(command, env=isolated_environment(auth_dir), stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
            for line in proc.stdout:
                event = json.loads(line)
                if event.get("kind") == "copy_started":
                    relative = event.get("relative_path", "")
                    if not re.fullmatch(r"(diffusion_models|text_encoders|vae|latent_upscale_models)/\.[A-Za-z0-9_.-]+\.[a-f0-9]{32}\.partial", relative):
                        raise ValueError("Unexpected temporary model path")
                    candidate = (Path(model_root) / relative).resolve()
                    if not candidate.is_relative_to(Path(model_root).resolve()):
                        raise ValueError("Temporary model path outside model folder")
                    partials.append(candidate)
                handle(event)
                if event.get("kind") == "complete":
                    success = True
                if event.get("kind") == "error":
                    failure = event
            returncode = proc.wait()
            if returncode or not success:
                raise RuntimeError(failure_message(failure))
        except KeyboardInterrupt:
            raise RuntimeError(ERRORS["cancelled"]) from None
        finally:
            if proc is not None:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                if proc.stdout:
                    proc.stdout.close()
            # SIGTERM may bypass the worker's finally block. Clean only paths
            # announced for this run, after the child has stopped writing.
            for partial in partials:
                try:
                    partial.unlink(missing_ok=True)
                except OSError:
                    print("一時コピーが残っています。接続復帰後に確認してください / A partial copy remains; check after reconnecting: " + str(partial))


def browser_download(manifest, drive_root, worker_source, *, auth_only=False, license_confirmed=False, repair_text=False):
    if auth_only and repair_text:
        raise ValueError(ERRORS["options"])
    model_root = Path(drive_root) / "models"
    missing = [m for m in manifest["files"] if not (model_root / m["folder"] / m["name"]).is_file()]
    repair_needed = repair_text and any(m["role"] == "text" and (model_root / m["folder"] / m["name"]).is_file()
                       and (model_root / m["folder"] / m["name"]).stat().st_size != m["bytes"] for m in manifest["files"])
    if not missing and not auth_only and not repair_needed:
        print("5ファイルは配置済みです。認証・再取得は不要です / All five models are present; no login or download needed.")
        return
    from IPython.display import HTML, display
    if not license_confirmed:
        display(HTML(license_panel()))
        print("ライセンス同意の確認待ちです。上のリンクで同意後、LICENSE_CONFIRMEDをオンにして③を再実行してください。認証コードはまだ発行していません。\nAccept the terms at the link above, enable LICENSE_CONFIRMED, then rerun ③. No approval code has been requested yet.")
        return
    root = RUNTIME_ROOT
    root.mkdir(parents=True, exist_ok=True)
    sdk = ensure_sdk(root)
    worker = root / "worker.py"
    worker.write_text(worker_source, encoding="utf-8")
    manifest_path = root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    panel = display(HTML("ブラウザ承認を準備中 / Preparing browser approval"), display_id=True)
    progress = display(HTML(""), display_id=True)
    auth = {"url": None, "code": ""}
    def handle(event):
        kind = event.get("kind")
        if kind == "auth_url":
            auth["url"] = event["url"]
        elif kind == "auth_code":
            auth["code"] = event["code"]
        elif kind == "authorized":
            panel.update(HTML("認証完了。モデルへのアクセスを確認中 / Authenticated; checking model access"))
        elif kind == "access_granted":
            panel.update(HTML("認証・モデルへのアクセス確認が完了 / Browser approval and model access confirmed"))
        elif kind in ("download", "downloaded", "progress", "copy_progress"):
            name = html.escape(event.get("file", ""))
            if kind in ("progress", "copy_progress"):
                done, total = event.get("done", 0), event.get("total")
                label = "Driveへコピー中 / Copying to Drive" if kind == "copy_progress" else "Colab内へ取得中 / Downloading to Colab"
                message = f"{label}: {name}<br>{done / 1e9:.2f} GB" + (f" / {total / 1e9:.2f} GB" if total else "")
            else:
                message = ("Colab内へ取得開始 / Downloading to Colab: " if kind == "download" else "コピー・サイズ確認済み / Copied; size confirmed: ") + name
            progress.update(HTML(message))
        elif kind == "complete":
            print("認証・アクセス確認が完了しました / Authentication and model access confirmed." if auth_only
                  else "モデルの取得が完了しました。④でファイルを確認し、Driveへの保存を確定してください / Models downloaded. Run ④ to check the files and finish saving to Drive.")
        if kind in ("auth_url", "auth_code") and auth["url"]:
            panel.update(HTML(auth_panel(auth["url"], auth["code"])))
    completed = False
    try:
        run_worker(sys.executable, worker, manifest_path, model_root, root, auth_only, handle, sdk=sdk, repair_text=repair_text)
        completed = True
    finally:
        # Remove the temporary authorization link/code from saved cell output.
        panel.update(HTML("ブラウザ認証の処理が完了しました / Browser authentication completed."
                          if completed else "ブラウザ認証の処理を停止しました。下のエラー詳細をご確認ください。<br>Browser authentication stopped. See the error details below."))
