"""Bounded, two-range downloads from My Drive. Shared by GPU and test notebooks."""
import json
import time
from concurrent.futures import ThreadPoolExecutor

API = "https://www.googleapis.com/drive/v3/files"
CHUNK = 4 * 1024**2
RESERVE = 12 * 1024**3  # Environment, source material and generated media
clock = time.monotonic


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_file(path, size):
    require(path.stat().st_size == size, "size")
    with path.open("rb") as stream:
        length = int.from_bytes(stream.read(8), "little")
        require(0 < length <= min(size - 8, 100_000_000), "header")
        header = json.loads(stream.read(length))
    offsets = sorted(tuple(v["data_offsets"]) for k, v in header.items() if k != "__metadata__")
    pos = 0
    for start, end in offsets:
        require(start == pos and start <= end, "offset")
        pos = end
    require(pos > 0 and pos == size - 8 - length, "payload")


def lookup(session, parts, size):
    parent = "root"
    for index, name in enumerate(parts):
        quoted = name.replace("\\", "\\\\").replace("'", "\\'")
        query = f"'{parent}' in parents and trashed=false and name='{quoted}'"
        params = dict(q=query, spaces="drive", pageSize=2,
                      fields="nextPageToken,incompleteSearch,files(id,name,mimeType,size,version)")
        with session.get(API, params=params, timeout=(15, 60)) as response:
            response.raise_for_status()
            data = response.json()
        matches = data.get("files", [])
        require(len(matches) == 1 and not data.get("nextPageToken") and
                not data.get("incompleteSearch"), "missing_or_ambiguous_path")
        item = matches[0]
        require(item["name"] == name, "path")
        if index < len(parts) - 1:
            require(item["mimeType"] == "application/vnd.google-apps.folder", "folder")
        parent = item["id"]
    require(int(item.get("size", -1)) == size and item.get("version"), "metadata")
    return item["id"], item["version"]


def resolve(session, parts, size, stop, stats, lookup_fn):
    """Bound transient metadata failures too. Don't loop on auth or quota errors."""
    from requests.exceptions import ConnectionError, Timeout, ChunkedEncodingError
    for attempt in range(3):
        require(not stop.is_set(), "aborted")
        try:
            return lookup_fn(session, parts, size)
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            transient = isinstance(exc, (ConnectionError, Timeout, ChunkedEncodingError))
            if attempt == 2 or not (transient or status in (500, 502, 503, 504)):
                raise
            stats["retries"] += 1
            stop.wait(2 ** attempt)


def range_copy(session, file_id, part, size, begin, end, progress, stop):
    """Copy [begin,end). Separate file handles so no shared seek position."""
    from requests.exceptions import ConnectionError, Timeout, ChunkedEncodingError
    pos = begin
    with part.open("r+b", buffering=0) as stream:
        stream.seek(pos)
        for attempt in range(3):
            require(not stop.is_set(), "aborted")
            try:
                headers = {"Range": f"bytes={pos}-{end-1}", "Accept-Encoding": "identity"}
                with session.get(API + "/" + file_id, params={"alt": "media"}, headers=headers,
                                 stream=True, timeout=(15, 90)) as r:
                    if r.status_code in (500, 502, 503, 504):
                        raise ConnectionError()
                    require(r.status_code == 206, f"http_{r.status_code}")
                    require(r.headers.get("Content-Range") == f"bytes {pos}-{end-1}/{size}", "range")
                    for block in r.iter_content(CHUNK):
                        require(not stop.is_set(), "aborted")
                        require(pos + len(block) <= end, "long_response")
                        require(stream.write(block) == len(block), "short_write")
                        pos += len(block)
                        progress(len(block))
                    if pos == end:
                        return attempt
            except (ConnectionError, Timeout, ChunkedEncodingError):
                if pos == end:
                    raise
            if attempt < 2:
                stop.wait(2 ** attempt)
    raise ValueError("incomplete_range")


def snapshot(path):
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns


def download(creds, src, part, size, progress, stop, stats, *, lookup_fn=lookup):
    from google.auth.transport.requests import AuthorizedSession
    parts = src.relative_to("/content/drive/MyDrive").parts

    def identity():
        t = clock()
        try:
            with AuthorizedSession(creds) as session:
                return resolve(session, parts, size, stop, stats, lookup_fn)
        finally:
            stats["lookup_s"] = round(stats["lookup_s"] + (clock() - t), 3)

    original = identity()

    def worker(a, b):
        try:
            with AuthorizedSession(creds) as session:
                return range_copy(session, original[0], part, size, a, b, progress, stop)
        except Exception:
            stop.set()
            raise

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(worker, a, b) for a, b in ((0, size // 2), (size // 2, size))]
        for job in jobs:
            stats["retries"] += job.result()
    require(original == identity(), "changed_version")
