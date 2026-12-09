"""Isolated Hugging Face browser login and missing-file downloads."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import uuid
from urllib.parse import urlsplit

HUB_VERSION = "2.5.0"
APPROVAL_HOSTS = {"huggingface.co", "hf.co"}


class ApprovalResponseError(ValueError):
    pass


class LocalSpaceError(OSError):
    pass


class ModelSizeError(ValueError):
    def __init__(self, stage, actual, expected):
        self.stage, self.actual, self.expected = stage, actual, expected


def check_new_size(path, expected, stage):
    """Only stat files just downloaded/copied; never scan model contents."""
    actual = path.stat().st_size
    if actual != expected:
        raise ModelSizeError(stage, actual, expected)


def download_model(hub, manifest, spec, root, send, *, repair=False):
    """Download on local disk, then copy using one Drive write handle."""
    destination = root / spec["folder"] / spec["name"]
    expected = spec["bytes"]
    if destination.is_file() and (not repair or destination.stat().st_size == expected):
        return False
    from huggingface_hub import constants
    staging = Path(constants.HF_HOME) / "downloads"
    staging.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(staging).free < expected + 512 * 1024**2:
        raise LocalSpaceError("Insufficient local staging space")
    # The parent removes HF_HOME after the child exits, also on cancellation.
    # Each successful file frees its staging directory before the next download.
    with tempfile.TemporaryDirectory(prefix="model-", dir=staging) as temporary:
        send({"kind": "download", "file": spec["name"]})
        local = Path(hub.hf_hub_download(repo_id=manifest["repo_id"], revision=manifest["revision"],
                         filename=spec["folder"] + "/" + spec["name"], local_dir=temporary,
                         token=True, tqdm_class=progress_class(send, spec["name"])))
        check_new_size(local, expected, "download_size")
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_name("." + destination.name + "." + uuid.uuid4().hex + ".partial")
        backup = None
        try:
            send({"kind": "copy_started", "relative_path": str(partial.relative_to(root)).replace("\\", "/")})
            send({"kind": "copy_progress", "file": spec["name"], "done": 0, "total": expected})
            copied, last_report = 0, time.monotonic()
            with local.open("rb") as source, partial.open("xb") as target:
                while chunk := source.read(8 * 1024**2):
                    target.write(chunk)
                    copied += len(chunk)
                    if time.monotonic() - last_report >= 1 or copied == expected:
                        send({"kind": "copy_progress", "file": spec["name"], "done": copied, "total": expected})
                        last_report = time.monotonic()
            check_new_size(partial, expected, "copy_size")
            # Recheck after transfer so a completed manual upload is preserved.
            if destination.is_file():
                if not repair or destination.stat().st_size == expected:
                    return False
                backup = destination.with_name(destination.name + ".invalid-" + uuid.uuid4().hex[:8])
                destination.rename(backup)
            try:
                partial.rename(destination)
            except BaseException:
                if backup is not None and not destination.exists():
                    backup.rename(destination)
                raise
            try:
                check_new_size(destination, expected, "copy_size")
            except ModelSizeError:
                destination.rename(destination.with_name(destination.name + ".invalid-" + uuid.uuid4().hex[:8]))
                raise
            send({"kind": "downloaded", "file": spec["name"]})
            return True
        finally:
            partial.unlink(missing_ok=True)


def approval_url(value):
    parsed = urlsplit(value)
    if parsed.scheme != "https" or parsed.netloc not in APPROVAL_HOSTS or parsed.username:
        raise ApprovalResponseError("Unexpected approval URL")
    return value


class LoginOutput(io.TextIOBase):
    """Convert the pinned SDK's public interpreter_login output into safe events.

    Do not forward arbitrary SDK output. Access/refresh tokens never enter the
    notebook output protocol; only the browser URL and temporary user code do.
    """
    def __init__(self, send):
        self.send, self.buffer = send, ""
        self.url_shown = False

    def write(self, value):
        self.buffer += value
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            line = line.strip()
            if line.startswith("https://"):
                self.send({"kind": "auth_url", "url": approval_url(line)})
                self.url_shown = True
            elif line.startswith("And enter the code:"):
                code = line.split(":", 1)[1].strip()
                if not re.fullmatch(r"[A-Za-z0-9-]{3,40}", code):
                    raise ApprovalResponseError("Unexpected approval code")
                self.send({"kind": "auth_code", "code": code})
        return len(value)

    def flush(self):
        pass


def error_event(exc, stage):
    """Only allow diagnostic fields that cannot contain tokens, URLs or bodies."""
    event = {"kind": "error", "stage": "auth_response" if isinstance(exc, ApprovalResponseError) else stage}
    if isinstance(exc, ModelSizeError):
        event.update(stage=exc.stage, actual_bytes=exc.actual, expected_bytes=exc.expected)
    elif isinstance(exc, LocalSpaceError):
        event["stage"] = "local_space"
    name = type(exc).__name__
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", name):
        event["exception"] = name
    current, seen = exc, set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        response = getattr(current, "response", None)
        status = getattr(response, "status_code", None)
        if isinstance(status, int) and 100 <= status <= 599:
            event["http_status"] = status
        code = getattr(current, "error_code", None)
        if code in ("access_denied", "expired_token", "invalid_client", "unauthorized_client", "invalid_grant", "invalid_request"):
            event["oauth_error"] = code
        current = current.__cause__ or current.__context__
    return event


def progress_class(send, name):
    from tqdm import tqdm

    class Progress(tqdm):
        def __init__(self, *args, **kwargs):
            kwargs.update(file=io.StringIO(), disable=False)
            self.last_report = 0
            super().__init__(*args, **kwargs)

        def update(self, n=1):
            result = super().update(n)
            now = time.monotonic()
            if now - self.last_report >= 1 or (self.total and self.n >= self.total):
                self.last_report = now
                send({"kind": "progress", "file": name, "done": self.n, "total": self.total})
            return result

    return Progress


def run_job(manifest, model_root, auth_only, send, *, repair_text=False):
    root = Path(model_root)
    if auth_only and repair_text:
        send({"kind": "error", "stage": "options"})
        return 1
    missing = [m for m in manifest["files"] if not (root / m["folder"] / m["name"]).is_file()
               or (repair_text and m["role"] == "text" and (root / m["folder"] / m["name"]).stat().st_size != m["bytes"])]
    if not missing and not auth_only:
        send({"kind": "complete", "mode": "already_present", "downloaded": 0})
        return 0
    stage = "setup"
    login_output = None
    try:
        import huggingface_hub as hub
        from huggingface_hub.utils import logging
        if hub.__version__ != HUB_VERSION:
            send({"kind": "error", "stage": "version"})
            return 1
        logging.set_verbosity_error()
        stage = "auth"
        send({"kind": "status", "stage": stage})
        # Public API, forced fresh login in this private, temporary HF_HOME.
        # main() supplies an explicitly non-TTY stream, so no token menu is shown.
        login_output = LoginOutput(send)
        with contextlib.redirect_stdout(login_output):
            hub.interpreter_login(skip_if_logged_in=False)
        if hub.get_token() is None:
            send({"kind": "error", "stage": "auth"})
            return 1
        send({"kind": "authorized"})
        stage = "access"
        # Repository access only: no model data or headers are scanned.
        hub.auth_check(repo_id=manifest["repo_id"], repo_type="model", token=True)
        send({"kind": "access_granted"})
        if auth_only:
            send({"kind": "complete", "mode": "auth_only", "downloaded": 0})
            return 0
        stage = "download"
        downloaded = 0
        for spec in missing:
            downloaded += int(download_model(hub, manifest, spec, root, send,
                                            repair=repair_text and spec["role"] == "text"))
        complete = all((root / m["folder"] / m["name"]).is_file() for m in manifest["files"])
        send({"kind": "complete" if complete else "error", "stage": "download",
              "mode": "download", "downloaded": downloaded})
        return 0 if complete else 1
    except KeyboardInterrupt:
        send({"kind": "error", "stage": "cancelled"})
        return 130
    except Exception as exc:
        if stage == "auth" and login_output is not None and not login_output.url_shown:
            stage = "auth_request"
        # Never return raw exception text, response bodies, request headers or URLs.
        send(error_event(exc, stage))
        return 1


def main():
    # Windows NUL can report isatty() == True despite DEVNULL in the launcher.
    # This worker is protocol-only; always use the SDK's non-interactive browser route.
    sys.stdin = io.StringIO()
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--models", required=True)
    parser.add_argument("--auth-only", action="store_true")
    parser.add_argument("--repair-text", action="store_true")
    parser.add_argument("--sdk")
    args = parser.parse_args()
    if args.sdk:
        sys.path.insert(0, args.sdk)
    manifest = json.loads(Path(args.manifest).read_text("utf-8"))
    output = sys.stdout
    def send(event):
        print(json.dumps(event, ensure_ascii=False), file=output, flush=True)
    return run_job(manifest, args.models, args.auth_only, send, repair_text=args.repair_text)


if __name__ == "__main__":
    raise SystemExit(main())
