"""Sample device-wide VRAM and runtime RAM without loading models or tensors."""
import copy
import math
import os
from pathlib import Path
import subprocess
import threading
import time


def memory_sample():
    result = {"gpu_used_mib": None, "ram_used_mib": None, "ram_source": None}
    if os.name != "posix":
        return result
    # Colab has one assigned GPU. Include all visible device usage, including
    # the separate ComfyUI process; parent torch allocator stats would miss it.
    try:
        process = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=2)
        if process.returncode == 0:
            numbers = [float(row.strip()) for row in process.stdout.splitlines() if row.strip()]
            if numbers:
                result["gpu_used_mib"] = sum(numbers)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    # Match Colab's _serverextension/_ram_utils.py: MemTotal - MemAvailable.
    # cgroup accounting can cover a different scope, so never substitute it.
    try:
        info = {}
        for row in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            fields = row.split()
            if fields and fields[0] in ("MemTotal:", "MemAvailable:"):
                if len(fields) != 3 or fields[2] != "kB":
                    raise ValueError("Invalid system RAM entry")
                info[fields[0][:-1]] = int(fields[1])
        total, available = info["MemTotal"], info["MemAvailable"]
        if total > 0 and 0 <= available <= total:
            result.update(ram_used_mib=(total - available) / 1024,
                          ram_source="system_meminfo")
    except (OSError, ValueError, KeyError):
        pass  # Keep RAM unavailable rather than report a different metric.
    return result


class PerformanceRecorder:
    def __init__(self, probe=memory_sample, interval=2.0, clock=time.monotonic):
        self.probe, self.interval, self.clock = probe, interval, clock
        self.lock = threading.RLock()
        self.done = threading.Event()
        self.phases = {}
        self.current = None
        self.since = self.clock()
        self.ram_source = None
        self.thread = None
        self.latest = None

    def set_phase(self, name):
        with self.lock:
            now = self.clock()
            if name == self.current:
                return
            if self.current is not None:
                self.phases[self.current]["seconds"] += now - self.since
            self.current, self.since = name, now
            if name is not None:
                self.phases.setdefault(name, {"seconds": 0.0, "samples": 0,
                    "peak_gpu_used_mib": None, "peak_ram_used_mib": None})

    def start(self):
        self.set_phase("preparing")
        self.thread = threading.Thread(target=self._loop, daemon=True, name="ltx25-metrics")
        try:
            self.thread.start()
        except RuntimeError:
            # Timing still works when a memory-sampling thread is unavailable.
            self.thread = None

    def sample(self):
        try:
            values = self.probe()
        except Exception:
            return  # Instrumentation must never fail a generation.
        with self.lock:
            if self.current is None or self.done.is_set():
                return
            record = self.phases[self.current]
            record["samples"] += 1
            current = {}
            for field in ("gpu_used_mib", "ram_used_mib"):
                value = values.get(field)
                if isinstance(value, (int, float)) and math.isfinite(value) and value >= 0:
                    current[field] = value
                    key = "peak_" + field
                    record[key] = max(record[key] or 0, value)
            # Transient readout, deliberately excluded from saved stage statistics.
            self.latest = (time.monotonic(), current)
            self.ram_source = values.get("ram_source") or self.ram_source

    def _loop(self):
        while not self.done.is_set():
            self.sample()
            self.done.wait(self.interval)

    def stop(self):
        self.done.set()
        self.set_phase(None)
        if self.thread is not None:
            self.thread.join(timeout=3)
        return self.snapshot()

    def snapshot(self):
        with self.lock:
            phases = copy.deepcopy(self.phases)
            if self.current is not None:
                phases[self.current]["seconds"] += self.clock() - self.since
            for record in phases.values():
                record["seconds"] = round(record["seconds"], 3)
            return {"sample_interval_seconds": self.interval, "ram_source": self.ram_source,
                    "scope": "Input preparation through local MP4 completion; excludes ZIP and Drive saving",
                    "memory_scope": "Sampled device-wide GPU usage and system RAM (MemTotal - MemAvailable, matching Colab); not instantaneous allocation peaks",
                    "phases": phases}
