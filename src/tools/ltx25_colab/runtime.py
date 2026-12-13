"""Colab-only setup and a private, notebook-controlled ComfyUI process."""
import base64
import concurrent.futures
import datetime
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from ltx25_upload import UploadManager
from ltx25_download import DownloadManager, describe_file
from ltx25_metrics import PerformanceRecorder

from ltx25_core import (FPS, MAX_SECONDS, atomic_copy, automatic_name, build_graph, existing_models, inspect_audio,
                        output_video, prepare_inputs, safe_name)

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "manifest.json").read_text("utf-8"))
TEMPLATE = json.loads((HERE / "workflow.json").read_text("utf-8"))
COMFY_PIN = "2c75dc1b379a59e0880619d029607af5169a62ef"
COMFY_TAG = "v0.44.0"
DEFAULT_DRIVE = "/content/drive/MyDrive/LTX25_Colab"
DECODE_EXTENSION = "ltx25_colab_decode"


def install_decode_extension(comfy):
    directory = Path(comfy) / "custom_nodes" / DECODE_EXTENSION
    directory.mkdir(parents=True, exist_ok=True)
    for name in ("tiled_decode", "guide"):
        (directory / (name + ".py")).write_text((HERE / ("ltx25_" + name + ".py")).read_text("utf-8"), encoding="utf-8")
    (directory / "__init__.py").write_text(
        "from .tiled_decode import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS\n"
        "from .guide import GUIDE_NODE_CLASS_MAPPINGS, GUIDE_NODE_DISPLAY_NAME_MAPPINGS\n"
        "NODE_CLASS_MAPPINGS.update(GUIDE_NODE_CLASS_MAPPINGS)\n"
        "NODE_DISPLAY_NAME_MAPPINGS.update(GUIDE_NODE_DISPLAY_NAME_MAPPINGS)\n", encoding="utf-8")


def system_ram_gib():
    limits = []
    try:
        line = next(line for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemTotal:"))
        limits.append(int(line.split()[1]) * 1024)
    except (OSError, StopIteration, ValueError):
        pass
    for name in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            value = Path(name).read_text().strip()
            if value.isdigit() and 0 < int(value) < 2**60:
                limits.append(int(value))
        except OSError:
            pass
    return min(limits) / 1024**3 if limits else None


def log_tail(path, count=14000):
    try:
        with Path(path).open("rb") as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - count))
            return stream.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def execution_error_message(status):
    """Keep the actual exception, never a tail of serialized input tensors."""
    messages = status.get("messages", [])
    for item in reversed(messages):
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        kind, data = item[0], item[1]
        if kind != "execution_error" or not isinstance(data, dict):
            continue
        name = str(data.get("exception_type") or "ExecutionError")[:200]
        message = str(data.get("exception_message") or "原因が記録されていません / No exception message")[:3000].strip()
        node = str(data.get("node_id") or "?")[:100]
        node_type = str(data.get("node_type") or "?")[:150]
        trace = data.get("traceback") or []
        trace = "".join(str(line) for line in trace) if isinstance(trace, list) else str(trace)
        return (f"{name}: {message}\nノード / Node: {node} ({node_type})\n\n"
                + trace[-6000:]).strip()
    return "実行エンジンがエラーを返しました。ログを表示して確認してください / Engine failed. Open Show log for details."


class ColabApp:
    def __init__(self, root="/content/ltx25_colab", drive_root=DEFAULT_DRIVE):
        self.root, self.drive_root = Path(root), Path(drive_root)
        self.upload_names = {}  # Original names outlive short-lived upload receipts.
        self.models = self.drive_root / "models"
        self.comfy = self.root / ("ComfyUI_" + COMFY_PIN[:12])
        self.venv = self.root / ("venv_" + COMFY_PIN[:12])
        self.backend_output = self.root / "backend_output"
        self.input_root = self.root / "input"
        self.log = self.root / "backend.log"
        self.install_log = self.root / "install.log"
        self.process = None
        self.port = None
        self.ready = False
        self.backend_used = False
        self.info = {}
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.state = {"busy": False, "phase": "ready", "message": "", "result": None, "error": "",
                      "started": None, "elapsed_seconds": None, "operation": None, "manual_restart": False,
                      "last_seed": None}
        self.artifacts = {}
        self.last_job = None
        self.callback_name = "ltx25." + uuid.uuid4().hex
        self.uploads = UploadManager(self.root / "uploads")
        self.downloads = DownloadManager()
        self.recorder = None
        self.pending_save = None
        self.elapsed_offset = 0
        self.transport = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def command(self, args, label):
        print(label, flush=True)
        with self.install_log.open("a", encoding="utf-8") as log:
            proc = subprocess.Popen([str(a) for a in args], stdout=log, stderr=subprocess.STDOUT)
            while proc.poll() is None:
                time.sleep(1)
        if proc.returncode:
            raise RuntimeError(label + "\n" + log_tail(self.install_log, 6000))

    def api(self, route, payload=None, timeout=30):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{route}", data=data,
                                         headers={"Content-Type": "application/json"})
        try:
            with self.transport.open(request, timeout=timeout) as response:
                body = response.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as exc:
            raise RuntimeError(exc.read().decode("utf-8", errors="replace")[-5000:]) from None

    def initialize(self, *, model_loader=None):
        from google.colab import drive
        import torch
        started = time.monotonic()
        if self.state["busy"]:
            raise RuntimeError("処理の完了を待ってください / Wait for the current operation")
        if not torch.cuda.is_available():
            raise RuntimeError("GPUランタイムを選択してください / Select a GPU runtime")
        gpu = torch.cuda.get_device_properties(0)
        if re.search(r"\bT4\b", gpu.name, flags=re.IGNORECASE):
            self.ready = False
            self.update(phase="releasing", error="", message="T4を検出したためランタイムをリリースします / T4 detected; releasing this runtime")
            # Send the explanation before disconnecting: Colab may terminate
            # this Python process before any subsequent output can be delivered.
            print(f"{gpu.name}を検出したため、このランタイムをリリースします。\n"
                  "切断後に再接続し、①を実行してください。\n"
                  "T4 detected. Releasing this runtime. After disconnection, reconnect and run ① again.", flush=True)
            try:
                from google.colab import runtime
                runtime.unassign()
            except Exception as exc:
                self.update(phase="release_failed", error=str(exc))
                print("自動リリースを確認できませんでした。接続が残っている場合は、\n"
                      "「ランタイム → ランタイムを接続解除して削除」を選んでください。\n"
                      "Could not confirm automatic release. If still connected, choose Runtime → Disconnect and delete runtime.\n"
                      + str(exc)[:500], flush=True)
            else:
                self.update(phase="released", message="T4ランタイムをリリースしました / T4 runtime released")
                print("T4ランタイムをリリースしました。再接続後に①を実行してください。\n"
                      "T4 runtime released. Reconnect and run ① again.", flush=True)
            return
        ram = system_ram_gib()
        print(f"GPU: {gpu.name} / VRAM: {gpu.total_memory / 1024**3:.1f} GiB / RAM: {ram} GiB", flush=True)
        if torch.cuda.get_device_capability(0)[0] < 8:
            raise RuntimeError("試作版はL4 / A100を対象とします。GPUを変更してください / Choose L4 or A100")
        if ram is not None and ram < 40:
            raise RuntimeError("大容量RAMのランタイムを選択してください（試作版は40GiB以上を条件とします） / Choose a high-RAM runtime (40+ GiB prototype guard)")
        drive.mount("/content/drive")
        if model_loader is None:
            existing_models(self.models, MANIFEST)
            print("5モデルの存在を確認しました。内容検査はしません / Five files found; integrity scanning skipped.", flush=True)
        for path in (self.root, self.input_root, self.backend_output, self.drive_root / "output"):
            path.mkdir(parents=True, exist_ok=True)
        if self.process is not None and self.process.poll() is None and self.ready:
            if model_loader is not None:
                model_loader.confirm()
            print("準備完了 / Ready (existing session)")
            return
        if model_loader is None:
            versions = self.install_environment()
            categories = sorted({m["folder"] for m in MANIFEST["files"]})
            paths = {"ltx25": {"base_path": str(self.models), **{name: name for name in categories}}}
            model_info = {"model_integrity_check": "skipped; existence only", "model_storage": "Google Drive (direct)"}
        else:
            versions, paths, model_info = model_loader.prepare(self.install_environment)
        # JSON is a subset of YAML; paths are escaped without handwritten YAML quoting.
        config = self.root / "model_paths.yaml"
        config.write_text(json.dumps(paths), encoding="utf-8")
        install_decode_extension(self.comfy)
        self.start_backend()
        self.info = {"gpu": gpu.name, "vram_gib": gpu.total_memory / 1024**3, "ram_gib": ram,
                     "torch": versions["torch"], "comfy_tag": COMFY_TAG, "comfy_pin": COMFY_PIN,
                     **model_info, "version": MANIFEST["version"],
                     "colab_validation_note": "See technical notes for user-reported Colab measurements"}
        print(f"準備完了 / Ready · {time.monotonic() - started:.0f}秒 / seconds", flush=True)
        print("モデルは最初の生成時にロードします / Models load on the first generation.")

    def install_environment(self):
        import shutil
        if not (self.comfy / ".git").is_dir():
            self.command(["git", "clone", "--depth", "1", "--branch", COMFY_TAG,
                          "https://github.com/Comfy-Org/ComfyUI.git", self.comfy], "実行環境を取得 / Fetching the engine")
        pin = subprocess.check_output(["git", "-C", str(self.comfy), "rev-parse", "HEAD"], text=True).strip()
        if pin != COMFY_PIN:
            raise RuntimeError("実行環境の版が異なります。ランタイムを削除して再実行 / Engine revision mismatch; use a fresh runtime")
        python = self.venv / "bin" / "python"
        if not python.is_file():
            self.command([sys.executable, "-m", "venv", "--system-site-packages", "--without-pip", self.venv],
                         "専用Python環境を準備 / Preparing the private Python environment")
        versions = {}
        for name in ("torch", "torchvision", "torchaudio", "numpy"):
            try:
                versions[name] = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                pass
        constraints = self.root / "constraints.txt"
        constraints.write_text("\n".join(f"{k}=={v}" for k, v in versions.items()) + "\n", encoding="utf-8")
        stamp = self.venv / "ltx25_setup.json"
        wanted = {"pin": pin, "python": sys.version, "preserved": versions}
        if not stamp.is_file() or json.loads(stamp.read_text("utf-8")) != wanted:
            self.command([python, "-m", "pip", "install", "--disable-pip-version-check", "-q",
                          "--upgrade-strategy", "only-if-needed", "-c", constraints,
                          "-r", self.comfy / "requirements.txt"], "依存パッケージを準備 / Installing dependencies")
            stamp.write_text(json.dumps(wanted), encoding="utf-8")
        check = json.loads(subprocess.check_output([str(python), "-c",
            "import torch,json; print(json.dumps({'version':torch.__version__,'cuda':torch.cuda.is_available()}))"], text=True).strip().splitlines()[-1])
        if not check["cuda"] or check["version"] != versions["torch"]:
            raise RuntimeError("CUDA環境の確認に失敗 / CUDA environment check failed")
        try:
            import websocket  # noqa: F401
        except ImportError:
            self.command([sys.executable, "-m", "pip", "install", "-q", "websocket-client>=1.8,<2"],
                         "進捗表示を準備 / Preparing progress display")
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.command(["apt-get", "-qq", "update"], "音声処理を準備 / Preparing audio tools")
            self.command(["apt-get", "-qq", "install", "-y", "ffmpeg"], "音声処理を準備 / Installing audio tools")
        return versions

    def start_backend(self, *, cancelable=False):
        """Start only our private engine; installation and Drive mounting belong to ①."""
        if self.process is not None and self.process.poll() is None:
            raise RuntimeError("実行エンジンがまだ動いています / The previous engine is still running")
        self.ready = False
        if cancelable:
            self.check_cancel()
        python = self.venv / "bin" / "python"
        config = self.root / "model_paths.yaml"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        args = [python, "-u", self.comfy / "main.py", "--listen", "127.0.0.1", "--port", str(self.port),
                "--disable-auto-launch", "--disable-all-custom-nodes", "--whitelist-custom-nodes", DECODE_EXTENSION,
                "--disable-partner-nodes",
                "--disable-dynamic-vram", "--use-pytorch-cross-attention", "--disable-xformers",
                "--preview-method", "none", "--extra-model-paths-config", config,
                "--input-directory", self.input_root, "--output-directory", self.backend_output]
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"}
        with self.log.open("w", encoding="utf-8") as log:
            self.process = subprocess.Popen([str(a) for a in args], cwd=self.comfy, env=env,
                                            stdout=log, stderr=subprocess.STDOUT)
        print("実行エンジンを起動中 / Starting the engine", flush=True)
        try:
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline:
                if cancelable:
                    self.check_cancel()
                if self.process.poll() is not None:
                    raise RuntimeError(log_tail(self.log))
                try:
                    self.api("/system_stats", timeout=2)
                    break
                except (OSError, RuntimeError):
                    time.sleep(2)
            else:
                raise TimeoutError("起動待ちが時間切れ / Engine startup timed out\n" + log_tail(self.log))
            object_info = self.api("/object_info", timeout=10 if cancelable else 120)
            plan = {"width": 896, "height": 512, "frames": 96, "generation_frames": 97}
            classes = {n["class_type"] for mode in ("i2v", "flf2v", "lf2v", "t2v")
                       for audio_mode in ("file", "none") for tiled in (False, True)
                       for guide_memory in (False, True)
                       for n in build_graph(TEMPLATE, MANIFEST, {**plan, "mode": mode, "audio_mode": audio_mode, "guide_memory": guide_memory},
                                            "test", "test", 1, "test", tiled).values()}
            missing = classes - object_info.keys()
            if missing:
                raise RuntimeError("必要なノードがありません / Missing nodes: " + str(sorted(missing)))
            if cancelable:
                self.check_cancel()
        except BaseException:
            self.stop_backend()
            raise
        self.backend_used = False
        self.ready = True

    def prepare_generation_backend(self, plan, directory):
        # Judge the final duration, not the experimental-mode checkbox or the
        # internal 8n+1 frame count (a 12-second output uses 289 internal frames).
        if plan["frames"] <= MAX_SECONDS * FPS or not self.backend_used:
            return False
        self.check_cancel()
        self.update(phase="restarting", message=(
            "長尺生成に備えてエンジンを再起動しています。GPU接続と素材は保持されます / "
            "Restarting the engine for a long clip; keeping the GPU connection and inputs"))
        self.record_phase("restarting")
        # Preserve the previous log before start_backend opens a fresh one.
        (directory / "backend-before-restart.log").write_text(log_tail(self.log, 60000), encoding="utf-8")
        self.restart_backend()
        return True

    def restart_backend(self):
        """Shared restart path for automatic long clips and explicit idle maintenance."""
        self.check_cancel()
        try:
            self.stop_backend()  # Wait for actual process exit before launching another.
            self.check_cancel()
            self.start_backend(cancelable=True)
        except InterruptedError:
            raise
        except Exception as exc:
            raise RuntimeError("エンジンの再起動に失敗しました。①を再実行してください / "
                               "Engine restart failed. Rerun ①.\n" + str(exc)) from exc

    def restart_block_reason(self):
        # Called with self.lock held; transfer dispatch uses the same lock order.
        if self.state["busy"]:
            return "処理が終わるまでお待ちください / Wait for the current operation"
        if self.state["phase"] == "finished" or not self.ready:
            return "先に①を実行してください / Run ① first"
        if self.pending_save:
            return "先にDrive保存を再試行してください / Retry Drive save first"
        with self.uploads.lock, self.downloads.lock:
            if self.uploads.active or self.downloads.sessions:
                return "転送を完了または中止してください / Complete or cancel the file transfer first"
        return ""

    def manual_restart(self):
        started = time.monotonic()
        try:
            (self.root / "backend-before-manual-restart.log").write_text(log_tail(self.log, 60000), encoding="utf-8")
            self.restart_backend()
            seconds = time.monotonic() - started
            self.update(phase="complete", error="", message=(
                f"エンジンの再起動が完了しました（{seconds:.1f}秒）。次の動画を生成できます / "
                f"Engine restarted ({seconds:.1f}s). Ready to generate."))
        except Exception as exc:
            cancelled = isinstance(exc, InterruptedError)
            self.update(phase="cancelled" if cancelled else "error", error=str(exc), message=(
                "再起動を中止しました / Restart cancelled" if cancelled else
                "エンジンの再起動に失敗しました / Engine restart failed"))
            if not self.ready:
                self.update(error=str(exc) + "\n先に①を再実行してください / Rerun ① before continuing")
        finally:
            # Keep the previous result, artifacts, generation timings and inputs.
            self.update(busy=False, manual_restart=False)

    def stop_backend(self):
        self.ready = False
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=10)

    def update(self, **values):
        with self.lock:
            self.state.update(values)

    def check_cancel(self):
        if self.cancel.is_set():
            raise InterruptedError("中止しました / Cancelled")

    def source_file_name(self, path):
        path = Path(str(path).strip())
        return self.upload_names.get(str(path), path.name)

    def operation_elapsed(self):
        with self.lock:
            frozen = self.state["elapsed_seconds"]
            if frozen is not None:
                return frozen
            started = self.state["started"]
            return round(self.elapsed_offset + time.monotonic() - started, 2) if started is not None else None

    def record_phase(self, phase):
        if self.recorder is not None:
            self.recorder.set_phase(phase)

    def submit_and_wait(self, graph):
        import websocket
        client = uuid.uuid4().hex
        connection = websocket.create_connection(f"ws://127.0.0.1:{self.port}/ws?clientId={client}",
                                                  timeout=2, http_no_proxy=["127.0.0.1", "localhost"])
        prompt_id = None
        last_history = 0
        current_node = None
        try:
            self.check_cancel()
            response = self.api("/prompt", {"prompt": graph, "client_id": client}, timeout=120)
            prompt_id = response.get("prompt_id")
            if response.get("node_errors") or not prompt_id:
                if prompt_id:
                    self.api("/queue", {"delete": [prompt_id]})
                    self.api("/interrupt", {})
                raise RuntimeError("生成条件を受理できません / Workflow rejected:\n" + json.dumps(response, ensure_ascii=False))
            deadline = time.monotonic() + 7200
            while time.monotonic() < deadline:
                self.check_cancel()
                if self.process is not None and self.process.poll() is not None:
                    raise RuntimeError("実行エンジンが停止しました / Engine stopped\n" + log_tail(self.log, 6000))
                try:
                    event = connection.recv()
                    if isinstance(event, str):
                        message = json.loads(event)
                        data = message.get("data", {})
                        if data.get("prompt_id", prompt_id) == prompt_id:
                            if message.get("type") == "executing":
                                current_node = data.get("node")
                                phases = {"231": "テキストを処理 / Encoding text", "218:206": "第1パス / Pass 1 · 8 steps",
                                          "219:207": "第2パス / Pass 2 · 3 steps", "936": "映像を復号 / Decoding video",
                                          "save_video": "MP4を書き出し / Encoding MP4"}
                                if current_node in phases:
                                    self.update(message=phases[current_node])
                                metric_phases = {"271:216": "text", "231": "text", "218:206": "pass1",
                                                 "219:192": "upscale", "219:207": "pass2", "936": "decode",
                                                 "save_video": "encode"}
                                if current_node in metric_phases:
                                    self.record_phase(metric_phases[current_node])
                            elif message.get("type") == "progress":
                                label = "Pass 1" if current_node == "218:206" else "Pass 2" if current_node == "219:207" else "Processing"
                                self.update(message=f"{label} · {data.get('value', 0)} / {data.get('max', '?')}")
                except websocket.WebSocketTimeoutException:
                    pass
                if time.monotonic() - last_history >= 2:
                    last_history = time.monotonic()
                    entry = self.api("/history/" + prompt_id).get(prompt_id)
                    if entry:
                        status = entry.get("status", {})
                        if status.get("status_str") == "error":
                            raise RuntimeError(execution_error_message(status))
                        if status.get("completed"):
                            return entry
            raise TimeoutError("生成が時間切れになりました / Generation timed out")
        except BaseException:
            if prompt_id:
                try:
                    self.api("/queue", {"delete": [prompt_id]})
                    self.api("/interrupt", {})
                    # Acknowledging /interrupt does not mean sampling has stopped yet.
                    # Keep the operation busy until our private queue is drained.
                    stop_deadline = time.monotonic() + 30
                    while time.monotonic() < stop_deadline:
                        queue = self.api("/queue")
                        entries = queue.get("queue_running", []) + queue.get("queue_pending", [])
                        if not any(len(item) > 1 and item[1] == prompt_id for item in entries):
                            break
                        time.sleep(1)
                    else:
                        self.stop_backend()
                except (OSError, RuntimeError):
                    self.stop_backend()
            raise
        finally:
            connection.close()

    def result_files(self):
        with self.lock:
            return {kind: describe_file(path) for kind, path in self.artifacts.items()}

    def resolve_download(self, result_id, kind):
        with self.lock:
            if not self.state["result"] or result_id != self.state["result"]["id"] or kind not in self.artifacts:
                raise ValueError("出力がありません。表示を更新してください / No output; refresh the result")
            return self.artifacts[kind]

    def publish_result(self, context):
        self.update(result={"id": context["id"], "kind": "video", "plan": context["plan"],
                            "seed": context["seed"], "drive": str(context["destination"]),
                            "saved": context["saved"], "video_saved": context["video_saved"],
                            "files": self.result_files()})

    def finish_outputs(self, context):
        """Persist the primary MP4 first. Retry only unfinished auxiliary work."""
        c = context
        errors = []
        self.update(phase="saving", error="", message="MP4をDriveに保存 / Saving MP4 to Drive")
        if not c["video_saved"]:
            try:
                atomic_copy(c["video"], c["destination"] / c["video"].name)
                c["video_saved"] = True
            except Exception as exc:
                errors.append("MP4: " + str(exc))
        self.publish_result(c)
        # ZIP errors cannot hide a completed MP4 or undo its Drive save.
        self.update(message="素材・設定ZIPを準備 / Preparing inputs and settings ZIP")
        try:
            if not c["support_ready"]:
                for name, value in (("settings.json", c["settings"]), ("performance.json", c["performance"])):
                    (c["directory"] / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
                (c["directory"] / "backend.log").write_text(log_tail(self.log), encoding="utf-8")
                c["support_ready"] = True
            if not c["package_ready"]:
                partial = c["package"].with_suffix(".zip.partial")
                try:
                    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
                        for path in c["included"]:
                            archive.write(path, path.name, compress_type=zipfile.ZIP_STORED if path == c["video"] else zipfile.ZIP_DEFLATED)
                    partial.replace(c["package"])
                finally:
                    partial.unlink(missing_ok=True)
                c["package_ready"] = True
                with self.lock:
                    self.artifacts["package"] = c["package"]
                self.publish_result(c)
        except Exception as exc:
            errors.append("ZIP: " + str(exc))
        if c["video_saved"] and c["support_ready"]:
            self.update(message="素材・設定をDriveに保存 / Saving inputs and settings to Drive")
            for path in c["included"][1:] + ([c["package"]] if c["package_ready"] else []):
                if path.name in c["saved_files"]:
                    continue
                try:
                    atomic_copy(path, c["destination"] / path.name)
                    c["saved_files"].add(path.name)
                except Exception as exc:
                    errors.append(path.name + ": " + str(exc))
                    break
        c["saved"] = c["video_saved"] and c["package_ready"] and not errors
        self.pending_save = None if c["saved"] else c
        self.publish_result(c)
        self.update(phase="complete" if c["saved"] else "save_failed", error="\n".join(errors),
                    message=("生成・保存が完了しました / Video generated and saved" if c["saved"] else
                             "MP4保存済み。素材・ZIPの処理を再試行してください / MP4 saved; retry inputs and ZIP" if c["video_saved"] else
                             "生成済み。Drive保存を再試行するか取得してください / Generated; retry Drive save or download"))

    def retry_outputs(self, context):
        try:
            self.finish_outputs(context)
        except Exception as exc:
            self.update(phase="save_failed", error=str(exc), message="保存処理を再試行してください / Retry saving")
        finally:
            self.update(elapsed_seconds=self.operation_elapsed(), busy=False)

    def work(self, action, values):
        from ltx25_core import run_media
        job = uuid.uuid4().hex
        directory = self.input_root / job
        self.last_job = directory
        if action == "generate":
            self.recorder = PerformanceRecorder()
            self.recorder.start()
        try:
            if not self.ready and action == "generate":
                self.update(phase="restarting", message="中止後のエンジンを起動 / Starting engine after cancellation")
                self.start_backend(cancelable=True)
            self.update(message="入力素材を準備 / Preparing inputs", phase="preparing")
            guide_memory = values.get("guide_memory", True)
            if type(guide_memory) is not bool:
                raise ValueError("参照画像のメモリ確保設定が不正です / Invalid reference-image memory setting")
            auto_name = values.get("auto_name", True)
            if type(auto_name) is not bool:
                raise ValueError("自動命名の設定が不正です / Invalid automatic naming setting")
            plan = prepare_inputs(values.get("image", ""), values.get("audio", ""), directory,
                                  values.get("start", "0"), values.get("seconds", 4 if values.get("audio_mode") == "none" else 6),
                                  values.get("shape", "landscape"), values.get("fit", "crop"), end=values.get("end"),
                                  mode=values.get("mode", "i2v"), audio_mode=values.get("audio_mode", "file"),
                                  long_mode=values.get("long_mode", False), end_image_path=values.get("end_image", ""))
            plan["guide_memory"] = guide_memory and plan["mode"] in ("flf2v", "lf2v")
            model_tag = getattr(self, "model_tag", None)
            if model_tag:
                plan["method"] = values.get("method", "8plus3")
                if plan["method"] not in ("8plus3", "full8"):
                    raise ValueError("生成方式が不正です / Invalid generation method")
            full8 = plan.get("method") == "full8"
            if plan["audio_mode"] == "file":
                plan["source_audio"] = self.source_file_name(values.get("audio", ""))
            for source_key, input_key in (("source_image", "image"), ("source_end_image", "end_image")):
                if plan.get(source_key):
                    plan[source_key] = self.source_file_name(values.get(input_key, ""))
            self.check_cancel()
            with self.lock:
                self.artifacts = {"audio": directory / "scene.wav"} if plan["audio_mode"] == "file" else {}
                if plan["mode"] in ("i2v", "flf2v"):
                    self.artifacts["image"] = directory / "start.png"
                if plan["mode"] in ("flf2v", "lf2v"):
                    self.artifacts["end_image"] = directory / "end.png"
            if action == "preview":
                self.update(result={"id": job, "kind": "preview", "plan": plan, "files": self.result_files()}, phase="complete",
                            message="入力を確認してください / Check the prepared inputs")
                return
            prompt = str(values.get("prompt", "")).strip()
            if not prompt or len(prompt) > 12000:
                raise ValueError("プロンプトを1〜12000文字で入力 / Enter a prompt (1–12000 characters)")
            seed_text = str(values.get("seed", "-1")).strip()
            seed = int(seed_text)
            if seed == -1:
                seed = secrets.randbits(53)
            if not 0 <= seed <= 2**53 - 1:
                raise ValueError("Seedは-1または0〜9007199254740991 / Invalid seed")
            title = automatic_name(plan["source_audio"], plan) if auto_name else safe_name(values.get("title", "clip"))
            if model_tag:
                title = model_tag + ("_F8_" if full8 else "_") + title
            stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
            name = f"{stamp}_{title}_{job[:8]}"
            graph = build_graph(TEMPLATE, MANIFEST, plan, job, prompt, seed, name, bool(values.get("tiled", False)))
            (directory / "workflow.api.json").write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
            restarted = self.prepare_generation_backend(plan, directory)
            self.check_cancel()
            self.update(phase="generating", message="モデルを読み込み・生成 / Loading models and generating")
            self.record_phase("loading")
            # A failed/cancelled submission can also leave allocations behind.
            self.backend_used = True
            entry = self.submit_and_wait(graph)
            # Keep the last completed inference seed across previews and engine restarts.
            # Rejected/failed attempts must not overwrite it with an unused candidate.
            self.update(last_seed=seed)
            self.check_cancel()
            source = output_video(entry, self.backend_output)
            # Faststart remux only: no second video encode. Keep exact selected duration.
            video = directory / (title + ".mp4")
            self.record_phase("finalize")
            audio_args = ["-map", "0:a:0"] if plan["audio_mode"] == "file" else ["-an"]
            run_media(["ffmpeg", "-v", "error", "-nostdin", "-i", source, "-map", "0:v:0", *audio_args,
                       "-c", "copy", "-movflags", "+faststart", "-t", f"{plan['seconds']:.9f}", video])
            settings = {"version": MANIFEST["version"], "mode": plan["mode"], "audio_mode": plan["audio_mode"],
                        "auto_name": auto_name, "output_name": video.name,
                        "output_audio": "source" if plan["audio_mode"] == "file" else "none", "created_utc": stamp, "prompt": prompt,
                        "seed": seed, "pass2_seed": None if full8 else 0, "steps": [8] if full8 else [8, 3],
                        "cfg": 1, "sampler": "euler_ancestral",
                        "clip": plan, "long_mode": plan["long_mode"], "tiled_decode": bool(values.get("tiled", False)),
                        "guide_memory": plan["guide_memory"],
                        "engine_restarted_before_generation": restarted,
                        "models": MANIFEST, "runtime": self.info,
                        "elapsed_seconds": self.operation_elapsed(),
                        "elapsed_scope": "Start through local MP4, including model loading; excluding packaging and Drive save"}
            if model_tag:
                settings["model"] = model_tag
                settings["method"] = plan["method"]
            performance = self.recorder.stop()
            self.recorder = None
            self.update(performance=performance)
            settings["performance_file"] = "performance.json"
            package = directory / (title + ".zip")
            included = [video, directory / "settings.json", directory / "performance.json",
                        directory / "workflow.api.json", directory / "backend.log"]
            if plan["audio_mode"] == "file":
                included.insert(1, directory / "scene.wav")
            if plan["mode"] in ("flf2v", "lf2v"):
                included.insert(1, directory / "end.png")
            if plan["mode"] in ("i2v", "flf2v"):
                included.insert(1, directory / "start.png")
            with self.lock:
                self.artifacts.update(video=video)
            destination = self.drive_root / "output" / name
            self.pending_save = {"id": job, "plan": plan, "seed": seed, "directory": directory,
                                 "destination": destination, "video": video, "package": package,
                                 "included": included, "settings": settings, "performance": performance,
                                 "saved": False, "video_saved": False, "support_ready": False,
                                 "package_ready": False, "saved_files": set()}
            self.publish_result(self.pending_save)
            self.finish_outputs(self.pending_save)
        except Exception as exc:
            self.update(phase="cancelled" if isinstance(exc, InterruptedError) else "error", error=str(exc),
                        message="中止しました / Cancelled" if isinstance(exc, InterruptedError) else "処理に失敗しました / Operation failed")
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "error.log").write_text(str(exc) + "\n" + log_tail(self.log), encoding="utf-8")
        finally:
            if self.recorder is not None:
                performance = self.recorder.stop()
                self.recorder = None
                self.update(performance=performance)
                try:
                    directory.mkdir(parents=True, exist_ok=True)
                    (directory / "performance.json").write_text(json.dumps(performance, indent=2), encoding="utf-8")
                except OSError:
                    pass
            # Freeze at completion/failure, before backend memory cleanup. The UI
            # keeps this value on subsequent polls and when the form is reopened.
            self.update(elapsed_seconds=self.operation_elapsed())
            try:
                # Drop previous graph tensors between jobs; do not reread or verify model files.
                if action == "generate":
                    self.api("/free", {"free_memory": True, "unload_models": False})
            except (OSError, RuntimeError):
                pass
            self.update(busy=False)

    def dispatch(self, action, values=None):
        values = values or {}
        if action in ("upload_abort", "upload_ping"):
            return self.uploads.dispatch(action, values)
        if action == "status":
            with self.lock:
                recorder = self.recorder
                restart_reason = self.restart_block_reason()
                return {**self.state, "elapsed": self.operation_elapsed(),
                        "restart_allowed": not bool(restart_reason), "restart_block_reason": restart_reason,
                        "performance": recorder.snapshot() if recorder is not None else self.state.get("performance")}
        if action == "cancel":
            self.cancel.set()
            return {"ok": True}
        if action.startswith("download_"):
            with self.lock:
                if action == "download_begin" and self.state["manual_restart"]:
                    raise RuntimeError("再起動が終わるまでお待ちください / Wait for the engine restart")
                return self.downloads.dispatch(action, values, self.resolve_download)
        if action == "logs":
            return {"text": log_tail(self.log)}
        if action == "audio_info":
            if self.state["busy"]:
                raise RuntimeError("処理中です / An operation is already running")
            path = values.get("path", "")
            return {**inspect_audio(path), "name": self.source_file_name(path)}
        if action == "image_thumbnail":
            if self.state["busy"]:
                raise RuntimeError("処理中です / An operation is already running")
            from PIL import Image, ImageOps
            path = Path(str(values.get("path", ""))).expanduser()
            if not path.is_file() or path.stat().st_size > 20 * 1024**2:
                raise ValueError("20MB以内の画像を指定してください / Choose an image up to 20 MB")
            with Image.open(path) as original:
                original.draft("RGB", (240, 160))
                frame = ImageOps.exif_transpose(original)
                frame.thumbnail((240, 160), Image.Resampling.LANCZOS)
                buffer = io.BytesIO()
                frame.convert("RGBA").save(buffer, format="PNG")
            return {"src": "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")}
        with self.lock:
            if self.state["busy"]:
                raise RuntimeError("処理中です / An operation is already running")
            if action == "restart":
                reason = self.restart_block_reason()
                if reason:
                    raise RuntimeError(reason)
                self.cancel.clear()
                self.state.update(busy=True, manual_restart=True, phase="restarting", error="", message=(
                    "エンジンを再起動しています。GPU接続・素材・生成済み動画は保持されます / "
                    "Restarting the engine; keeping the GPU connection, inputs and completed videos"))
                try:
                    self.pool.submit(self.manual_restart)
                except Exception as exc:
                    self.state.update(busy=False, manual_restart=False, phase="error", error=str(exc),
                                      message="再起動を開始できませんでした / Could not start the restart")
                    raise
                return {"ok": True}
            if action.startswith("upload_"):
                result = self.uploads.dispatch(action, values)
                if result.get("verified"):
                    self.upload_names[str(Path(result["path"]))] = result["name"]
                return result
            if action in ("preview", "generate"):
                resume_cancelled = action == "generate" and self.state["phase"] == "cancelled" and self.info
                if not self.ready and not resume_cancelled:
                    raise RuntimeError("①を実行してください / Run setup cell ① first")
                if getattr(self, "pending_save", None):
                    raise RuntimeError("先にDrive保存を再試行してください / Retry the pending Drive save first")
                self.cancel.clear()
                self.elapsed_offset = 0
                self.state.update(busy=True, error="", result=None, started=time.monotonic(),
                                  elapsed_seconds=None, performance=None, operation=action, phase="preparing", message="準備中 / Preparing")
                self.pool.submit(self.work, action, dict(values))
                return {"ok": True}
            if action == "retry_save":
                pending = getattr(self, "pending_save", None)
                if not pending:
                    return {"ok": True}
                self.elapsed_offset = self.state["elapsed_seconds"] or 0
                self.state.update(busy=True, elapsed_seconds=None, started=time.monotonic(), error="")
                self.pool.submit(self.retry_outputs, pending)
                return {"ok": True}
            if action == "finish":
                if getattr(self, "pending_save", None):
                    raise RuntimeError("先にDrive保存を再試行してください / Retry Drive save before finishing")
                self.stop_backend()
                from google.colab import drive
                drive.flush_and_unmount()
                self.state.update(phase="finished", message="ランタイムを接続解除して削除してください / Disconnect and delete the runtime")
                return {"ok": True}
        raise ValueError("Unknown action")

    def show(self):
        self.uploads.abort_active()
        from google.colab import output
        from IPython.display import HTML, JSON, display
        def callback(action, values=None):
            try:
                return JSON({"ok": True, "value": self.dispatch(action, values)})
            except Exception as exc:
                return JSON({"ok": False, "error": str(exc)})
        output.register_callback(self.callback_name, callback)
        html = (HERE / "form.html").read_text("utf-8").replace("__CALLBACK__", self.callback_name)
        markup, script = html.split("<script>", 1)
        display(HTML(markup))
        output.eval_js(script.rsplit("</script>", 1)[0], ignore_result=True)
