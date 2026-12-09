"""Read approved result artifacts in bounded chunks; never read arbitrary paths."""
import base64
import hashlib
from pathlib import Path
import re
import threading
import time

CHUNK_BYTES = 512 * 1024
MIMES = {".png": "image/png", ".wav": "audio/wav", ".mp4": "video/mp4", ".zip": "application/zip"}


def describe_file(path):
    path = Path(path)
    return {"name": path.name, "bytes": path.stat().st_size, "mime": MIMES[path.suffix.lower()]}


class DownloadManager:
    def __init__(self):
        self.sessions = {}
        self.closed = {}
        self.lock = threading.RLock()

    def dispatch(self, action, values, resolve):
        with self.lock:
            now = time.monotonic()
            self.sessions = {k: v for k, v in self.sessions.items() if now - v["touched"] < 900}
            self.closed = {k: v for k, v in self.closed.items() if now - v < 900}
            if action == "download_ping":
                return {"ok": True}
            identifier = values.get("id")
            if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
                raise ValueError("取得IDが不正です / Invalid download ID")
            if action == "download_close":
                self.sessions.pop(identifier, None)
                self.closed[identifier] = now
                return {"ok": True}
            if action == "download_begin":
                if identifier in self.sessions or identifier in self.closed or len(self.sessions) >= 4:
                    raise ValueError("取得を終了して再試行してください / Close the previous download and retry")
                path = Path(resolve(values.get("result_id"), values.get("kind")))
                info = describe_file(path)
                stat = path.stat()
                self.sessions[identifier] = {"path": path, "size": stat.st_size, "mtime": stat.st_mtime_ns,
                                             "offset": 0, "touched": now}
                return {**info, "id": identifier, "chunk_bytes": CHUNK_BYTES}
            item = self.sessions.get(identifier)
            if action != "download_chunk" or item is None:
                raise ValueError("取得をやり直してください / Restart the download")
            offset = values.get("offset")
            if type(offset) is not int or offset != item["offset"] or not 0 <= offset < item["size"]:
                raise ValueError("取得順序が一致しません / Download offset mismatch")
            stat = item["path"].stat()
            if (stat.st_size, stat.st_mtime_ns) != (item["size"], item["mtime"]):
                self.sessions.pop(identifier, None)
                raise ValueError("ファイルが変更されました / The file has changed")
            with item["path"].open("rb") as stream:
                stream.seek(offset)
                data = stream.read(min(CHUNK_BYTES, item["size"] - offset))
            if len(data) != min(CHUNK_BYTES, item["size"] - offset):
                raise ValueError("ファイルを読み切れません / Incomplete file read")
            item.update(offset=offset + len(data), touched=now)
            return {"offset": offset, "next": item["offset"], "base64": base64.b64encode(data).decode("ascii"),
                    "sha256": hashlib.sha256(data).hexdigest()}
