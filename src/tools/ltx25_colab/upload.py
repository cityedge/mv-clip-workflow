"""Bounded, sequential notebook uploads. Standard library only; no GPU or Drive."""
import base64
import hashlib
import hmac
from pathlib import Path
import re
import threading
import time

CHUNK_BYTES = 512 * 1024
UPLOAD_LIMITS = {
    "image": (20 * 1024**2, {".png", ".jpg", ".jpeg", ".webp", ".bmp"}),
    "audio": (100 * 1024**2, {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".mp4"}),
}


class UploadManager:
    def __init__(self, root):
        self.root = Path(root)
        self.active = {}
        self.completed = {}
        self.cancelled = {}
        self.lock = threading.RLock()

    def _id(self, values):
        identifier = values.get("id", "")
        if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
            raise ValueError("アップロードIDが不正です / Invalid upload ID")
        return identifier

    def _abort(self, identifier):
        item = self.active.get(identifier) or self.completed.get(identifier)
        if item:
            item["path"].unlink(missing_ok=True)
        self.active.pop(identifier, None)
        self.completed.pop(identifier, None)
        # A cancellation arriving before begin must also prevent that begin.
        self.cancelled[identifier] = time.monotonic()

    def abort_active(self):
        with self.lock:
            for identifier in list(self.active):
                self._abort(identifier)

    def _expire(self):
        now = time.monotonic()
        for identifier, item in list(self.active.items()):
            if now - item["touched"] > 900:
                self._abort(identifier)
        # Completed files remain ordinary inputs; only receipt metadata expires.
        self.completed = {k: v for k, v in self.completed.items() if now - v["touched"] <= 900}
        self.cancelled = {k: v for k, v in self.cancelled.items() if now - v <= 900}

    def dispatch(self, action, values=None):
        values = values or {}
        with self.lock:
            self._expire()
            if action == "upload_ping":
                return {"ok": True}
            identifier = self._id(values)
            if action == "upload_abort":
                self._abort(identifier)
                return {"ok": True, "cleaned": True}
            if action == "upload_begin":
                if identifier in self.cancelled or identifier in self.active or identifier in self.completed:
                    raise ValueError("新しいアップロードを開始してください / Start a new upload")
                if self.active:
                    raise RuntimeError("前のアップロードを中止してください / Cancel the previous upload first")
                kind, name, size = values.get("kind"), values.get("name"), values.get("size")
                if kind not in UPLOAD_LIMITS or not isinstance(name, str) or len(name) > 1024:
                    raise ValueError("形式を確認してください / Check the file type")
                limit, suffixes = UPLOAD_LIMITS[kind]
                suffix = Path(name).suffix.lower()
                if suffix not in suffixes or type(size) is not int or not 0 < size <= limit:
                    raise ValueError("形式またはサイズを確認してください / Check the file type or size")
                self.root.mkdir(parents=True, exist_ok=True)
                if (self.root / (identifier + suffix)).exists():
                    raise ValueError("新しいアップロードを開始してください / Start a new upload")
                path = self.root / (identifier + ".part")
                with path.open("xb"):
                    pass
                self.active[identifier] = {"path": path, "name": name, "suffix": suffix,
                    "size": size, "received": 0, "digests": [], "touched": time.monotonic()}
                return {"id": identifier, "chunk_bytes": CHUNK_BYTES, "received": 0}
            item = self.active.get(identifier)
            if item is None:
                raise ValueError("アップロードは中止済みか期限切れです / Upload cancelled or expired")
            try:
                if action == "upload_chunk":
                    offset, encoded, digest = values.get("offset"), values.get("base64"), values.get("sha256")
                    if type(offset) is not int or offset != item["received"]:
                        raise ValueError("転送順序が一致しません / Upload offset mismatch")
                    if not isinstance(encoded, str) or len(encoded) > 4 * ((CHUNK_BYTES + 2) // 3):
                        raise ValueError("転送データが大きすぎます / Upload chunk too large")
                    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
                        raise ValueError("転送確認値が不正です / Invalid upload digest")
                    data = base64.b64decode(encoded, validate=True)
                    expected = min(CHUNK_BYTES, item["size"] - offset)
                    if not data or len(data) != expected:
                        raise ValueError("転送サイズが一致しません / Upload chunk size mismatch")
                    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest):
                        raise ValueError("転送内容が一致しません / Upload content mismatch")
                    if item["path"].stat().st_size != offset:
                        raise ValueError("保存サイズが一致しません / Stored upload size mismatch")
                    with item["path"].open("ab") as stream:
                        stream.write(data)
                    item["received"] += len(data)
                    item["digests"].append(digest)
                    item["touched"] = time.monotonic()
                    return {"received": item["received"]}
                if action == "upload_finish":
                    if item["received"] != item["size"] or item["path"].stat().st_size != item["size"]:
                        raise ValueError("転送が完了していません / Upload is incomplete")
                    whole = hashlib.sha256()
                    with item["path"].open("rb") as stream:
                        for expected in item["digests"]:
                            data = stream.read(CHUNK_BYTES)
                            if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected):
                                raise ValueError("保存内容が元データと一致しません / Saved content differs from the source")
                            whole.update(data)
                        if stream.read(1):
                            raise ValueError("保存サイズが一致しません / Stored upload size mismatch")
                    destination = self.root / (identifier + item["suffix"])
                    item["path"].replace(destination)
                    item["path"] = destination
                    item["touched"] = time.monotonic()
                    self.completed[identifier] = item
                    del self.active[identifier]
                    return {"path": str(destination), "name": item["name"], "bytes": item["size"],
                            "sha256": whole.hexdigest(), "verified": True}
                raise ValueError("Unknown upload action")
            except Exception:
                self._abort(identifier)
                raise
