"""Select one model directory per ComfyUI category for a single GPU session."""
import os
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from drive_transfer import RESERVE, check_file, download, require, snapshot

MY_DRIVE = Path("/content/drive/MyDrive")


def authorize():
    from google.colab import auth
    import google.auth
    from google.auth.transport.requests import Request

    print("高速読み込み用にDriveと同じアカウントで認証してください。"
          " / Authorize the same Drive account for fast loading.", flush=True)
    auth.authenticate_user()
    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/drive.readonly"])
    credentials.refresh(Request())
    return credentials


class ModelLoader:
    def __init__(self, app, manifest, enabled):
        self.enabled = enabled
        self.root = app.root
        self.drive = app.models
        self.cache = self.root / "model_cache" / uuid.uuid4().hex
        self.groups = {}
        for spec in manifest["files"]:
            self.groups.setdefault(spec["folder"], []).append(spec)
        self.local = {}
        self.sources = {}
        self.stats = {"lookup_s": 0, "retries": 0}
        self.reason = ""
        self.finished = False

    def inspect_drive(self, *, headers=False):
        sources = {}
        for folder, specs in self.groups.items():
            for spec in specs:
                path = self.drive / folder / spec["name"]
                try:
                    sources[path] = snapshot(path)
                    require(path.is_file() and sources[path][0] == spec["bytes"], "size")
                    if headers and folder not in self.local:
                        check_file(path, spec["bytes"])
                except Exception as exc:
                    raise RuntimeError(
                        f"Driveのモデルを読み込めません。接続・保存先を確認し、欠損や破損はCPU版で修復してください。"
                        f" / Check Drive and the model folder. Restore missing or damaged models with the CPU notebook: {path.name}"
                    ) from exc
        if self.sources and sources != self.sources:
            raise RuntimeError("Driveのモデルが変わりました。新規ランタイムで再実行してください。"
                               " / Drive models changed. Use a fresh runtime.")
        self.sources = sources

    def stage(self, credentials, folder, spec, stop):
        name, size = spec["name"], spec["bytes"]
        dest = self.cache / folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(".part")
        received = 0
        last = -1
        lock = threading.Lock()
        start = time.monotonic()

        def progress(n):
            nonlocal received, last
            with lock:
                received += n
                if received * 10 // size > last:
                    last = received * 10 // size
                    print(f"{spec['role']}  {received/1e9:.2f} / {size/1e9:.2f} GB  {received/size:.0%}", flush=True)

        try:
            progress(0)
            with part.open("xb") as stream:
                stream.truncate(size)
                download(credentials, self.drive / folder / name, part, size, progress, stop, self.stats)
                os.fsync(stream.fileno())
            require(received == size, "byte_count")
            check_file(part, size)
            part.replace(dest)
            print(f"✓ {name}  {time.monotonic()-start:.1f} s", flush=True)
            return dest
        finally:
            part.unlink(missing_ok=True)

    def fallback(self, reason, message):
        self.reason = reason
        print(f"⚠ {message}", flush=True)

    def transfer(self, credentials, stop):
        for folder, specs in self.groups.items():
            if stop.is_set() or folder in self.local:
                continue
            completed = {}
            try:
                for spec in specs:
                    if stop.is_set():
                        return
                    if shutil.disk_usage(self.root).free < RESERVE + spec["bytes"]:
                        self.fallback("space", "一時ディスクの空き不足 / Low temporary disk space")
                        return
                    dest = self.stage(credentials, folder, spec, stop)
                    completed[dest] = snapshot(dest)
                # ComfyUI resolves an entire folder, including both VAEs or both 2.3 text files.
                self.local[folder] = completed
            except Exception as exc:
                self.fallback("transfer/" + folder,
                              f"{folder} の転送・検査失敗 / Transfer or validation failed ({type(exc).__name__})")
                return
            finally:
                if folder not in self.local:
                    for path in completed:
                        try:
                            path.unlink(missing_ok=True)
                        except OSError:
                            pass  # The incomplete category is never placed in model_paths.yaml.

    def describe(self):
        if self.reason:
            print("⚠ 残りはDriveから直接読み込みます。初回生成に時間がかかる場合があります。"
                  " / Remaining models use Drive directly. First generation may take longer.", flush=True)
        for folder in self.groups:
            location = "一時ディスク / Local" if folder in self.local else "Drive直接参照 / Direct"
            print(f"  {folder}  →  {location}", flush=True)

    def confirm(self, *, headers=False):
        self.inspect_drive(headers=headers)
        for files in self.local.values():
            for path, expected in files.items():
                if not path.is_file() or snapshot(path) != expected:
                    raise RuntimeError("一時モデルが変わりました。新規ランタイムで再実行してください。"
                                       " / Local model changed. Use a fresh runtime.")
        self.describe()

    def prepare(self, install):
        self.inspect_drive()
        credentials = None
        if self.enabled and not self.finished and len(self.local) < len(self.groups):
            self.reason = ""
            if not self.drive.is_relative_to(MY_DRIVE):
                self.fallback("path", "マイドライブ外の保存先 / Outside My Drive")
            else:
                try:
                    credentials = authorize()
                except Exception:
                    self.fallback("auth", "追加認証が完了しませんでした / Additional authorization unavailable")
        if credentials is None:
            versions = install()
        else:
            stop = threading.Event()
            with ThreadPoolExecutor(max_workers=1) as worker:
                job = worker.submit(self.transfer, credentials, stop)
                try:
                    versions = install()
                    job.result()
                finally:
                    stop.set()
        # Only inspect headers over the mount for files that will actually be read from it.
        self.confirm(headers=True)
        self.finished = True
        paths = {folder: str((self.cache if folder in self.local else self.drive) / folder)
                 for folder in self.groups}
        method = "DIRECT" if not self.local else "API-2" if len(self.local) == len(self.groups) else "mixed"
        info = {"model_integrity_check": "size, safetensors header and offsets",
                "model_storage": method, "fast_model_loading": self.enabled,
                "local_folders": list(self.local), "model_fallback": self.reason}
        return versions, {"ltx25": paths}, info
