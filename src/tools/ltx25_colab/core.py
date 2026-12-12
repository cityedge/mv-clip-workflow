"""Portable input preparation and graph binding; no model tensor inspection."""
import copy
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

FPS = 24
MAX_SECONDS = 12
LONG_MAX_SECONDS = 30
SIZES = {"landscape": (896, 512), "portrait": (512, 896), "square": (640, 640)}


def existing_models(root, manifest):
    # Deliberately no stat(size), hash, safetensors header or tensor reads.
    paths = {m["role"]: Path(root) / m["folder"] / m["name"] for m in manifest["files"]}
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError("モデルを配置してください / Place the missing models:\n" + "\n".join(missing))
    return paths


def parse_time(value):
    parts = str(value).strip().split(":")
    if not 1 <= len(parts) <= 3 or any(not p.strip() for p in parts):
        raise ValueError("開始位置は秒数または 分:秒 / Use seconds or minutes:seconds")
    numbers = [float(p) for p in parts]
    if any(not math.isfinite(n) or n < 0 for n in numbers) or any(n >= 60 for n in numbers[1:]):
        raise ValueError("開始位置が不正です / Invalid start time")
    result = 0.0
    for n in numbers:
        result = result * 60 + n
    return result


def clip_plan(start, seconds, source_duration, *, max_seconds=MAX_SECONDS):
    start = parse_time(start)
    seconds = float(seconds)
    if not math.isfinite(source_duration) or source_duration <= 0:
        raise ValueError("音源の長さを取得できません / Cannot determine audio duration")
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("秒数が不正です / Invalid duration")
    if seconds == 0:
        seconds = source_duration - start
    # Do not silently truncate an entire song to the allowed clip duration.
    if not 1 <= seconds <= max_seconds + 1e-6:
        raise ValueError(f"長さは1〜{max_seconds}秒。長い音源は区間を指定 / Choose 1–{max_seconds} seconds")
    if start + seconds > source_duration + 0.001:
        raise ValueError("指定区間が音源の末尾を超えています / Selection exceeds the audio length")
    count = max(1, int(math.floor(seconds * FPS + 0.5)))
    # Round down at the audio boundary instead of reading outside the source.
    if start + count / FPS > source_duration + 0.001:
        count = int(math.floor((source_duration - start) * FPS + 1e-6))
    if count < FPS:
        raise ValueError("1秒以上の音声が必要です / At least one second of audio is required")
    generated = 1 + 8 * ((count - 1 + 7) // 8)
    return {"start": start, "requested_seconds": seconds, "seconds": count / FPS,
            "frames": count, "generation_frames": generated, "fps": FPS}


def run_media(args, *, timeout=180):
    proc = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-5000:])
    return proc.stdout


def duration_limit(long_mode=False):
    if type(long_mode) is not bool:
        raise ValueError("長尺モードの設定が不正です / Invalid long-clip mode setting")
    return LONG_MAX_SECONDS if long_mode else MAX_SECONDS


def duration_plan(seconds, *, long_mode=False):
    """A standalone duration has no source boundary or audio start/end."""
    seconds = float(seconds)
    limit = duration_limit(long_mode)
    if not math.isfinite(seconds) or not 1 <= seconds <= limit:
        raise ValueError(f"長さは1〜{limit}秒で指定してください / Choose a duration from 1 to {limit} seconds")
    count = int(math.floor(seconds * FPS + 0.5))
    return {"start": None, "end": None, "source_duration": None, "requested_seconds": seconds,
            "seconds": count / FPS, "frames": count, "generation_frames": 1 + 8 * ((count - 1 + 7) // 8), "fps": FPS}


def audio_duration(path):
    data = json.loads(run_media(["ffprobe", "-v", "error", "-select_streams", "a:0",
                                "-show_entries", "stream=duration:format=duration", "-of", "json", path], timeout=30))
    if not data.get("streams"):
        raise ValueError("音声トラックがありません / No audio track")
    # Prefer the selected audio stream: a video's picture track may be longer.
    for value in (data["streams"][0].get("duration"), data.get("format", {}).get("duration")):
        try:
            duration = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(duration) and duration > 0:
            return duration
    raise ValueError("音源の長さを取得できません / Cannot determine audio duration")


def inspect_audio(path):
    if not Path(path).is_file():
        raise FileNotFoundError("音源を選択してください / Select an audio file")
    duration = audio_duration(path)
    if duration < 1:
        raise ValueError("1秒以上の音声が必要です / At least one second of audio is required")
    return {"duration": duration, "start": 0, "end": min(duration, 6)}


def prepare_inputs(image_path, audio_path, directory, start, seconds, shape, fit, *, end=None, mode="i2v", audio_mode="file", long_mode=False, end_image_path=""):
    limit = duration_limit(long_mode)
    if mode not in ("i2v", "flf2v", "t2v"):
        raise ValueError("生成モードが不正です / Invalid generation mode")
    if audio_mode not in ("file", "none"):
        raise ValueError("音源設定が不正です / Invalid audio mode")
    audio_path = Path(audio_path) if audio_mode == "file" else None
    directory = Path(directory)
    if audio_path is not None and not audio_path.is_file():
        raise FileNotFoundError("音源を選択してください / Select an audio file")
    # Only a blank starting-image field opts FLF2V into LF2V. A nonempty,
    # broken path must still fail, rather than silently dropping a user's guide.
    if mode == "flf2v" and not str(image_path or "").strip():
        mode = "lf2v"
    # T2V ignores both images; LF2V reads only the ending image.
    image_path = Path(image_path) if mode in ("i2v", "flf2v") else None
    if image_path is not None and not image_path.is_file():
        raise FileNotFoundError("開始画像を選択してください / Select a starting image")
    end_image_path = Path(end_image_path) if mode in ("flf2v", "lf2v") else None
    if end_image_path is not None and not end_image_path.is_file():
        raise FileNotFoundError("終了画像を選択してください / Select an ending image")
    if shape not in SIZES or fit not in ("crop", "contain"):
        raise ValueError("画面設定が不正です / Invalid canvas settings")
    if audio_path is not None:
        if end is not None:
            seconds = parse_time(end) - parse_time(start)
            if seconds <= 0:
                raise ValueError("終了は開始より後にしてください / End must be after start")
        source_duration = audio_duration(audio_path)
        plan = clip_plan(start, seconds, source_duration, max_seconds=limit)
        plan.update(end=plan["start"] + plan["seconds"], source_duration=source_duration)
    else:
        plan = duration_plan(seconds, long_mode=long_mode)
    directory.mkdir(parents=True, exist_ok=False)
    size = SIZES[shape]
    for source, filename in ((image_path, "start.png"), (end_image_path, "end.png")):
        if source is None:
            continue
        from PIL import Image, ImageOps
        with Image.open(source) as original:
            frame = ImageOps.exif_transpose(original).convert("RGBA")
            background = Image.new("RGBA", frame.size, "black")
            background.alpha_composite(frame)
            frame = background.convert("RGB")
            if fit == "crop":
                frame = ImageOps.fit(frame, size, method=Image.Resampling.LANCZOS)
            else:
                frame = ImageOps.pad(frame, size, method=Image.Resampling.LANCZOS, color="black")
            frame.save(directory / filename)
    if audio_path is not None:
        prepare_audio(audio_path, directory, plan)
    plan.update(mode=mode, audio_mode=audio_mode, long_mode=long_mode, width=size[0], height=size[1],
                fit=fit if image_path is not None or end_image_path is not None else None, shape=shape,
                source_image=image_path.name if image_path is not None else None,
                source_end_image=end_image_path.name if end_image_path is not None else None,
                source_audio=audio_path.name if audio_path is not None else None)
    return plan


def prepare_audio(audio_path, directory, plan):
    # Decode only the selected interval. Source media are never written.
    playback_count = plan["frames"] * 48000 // FPS
    # Input seeking (with FFmpeg's default accurate transcode seek) must precede -i;
    # output-side -ss would discard samples AFTER the duration-limiting filter.
    run_media(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{plan['start']:.9f}", "-i", audio_path,
               "-t", f"{plan['seconds']:.9f}", "-map", "0:a:0", "-vn",
               "-af", f"aresample=48000,apad=whole_len={playback_count},atrim=end_sample={playback_count}",
               "-ac", "2", "-c:a", "pcm_s16le", directory / "scene.wav"])
    conditioning_count = round(plan["generation_frames"] * 44100 / FPS)
    run_media(["ffmpeg", "-v", "error", "-nostdin", "-i", directory / "scene.wav", "-af",
               f"aresample=44100,apad=whole_len={conditioning_count},atrim=end_sample={conditioning_count}",
               "-ac", "2", "-c:a", "pcm_f32le", directory / "conditioning.wav"])


def add_frame_pair(graph, end_image, *, include_start=True, guide_memory=True):
    """Apply first/last, or last-only, guides at each pass's resolution."""
    graph["flf:end"] = {"class_type": "LoadImage", "inputs": {"image": end_image}}
    graph["flf:prepare"] = copy.deepcopy(graph["218:280"])
    graph["flf:prepare"]["inputs"]["image"] = ["flf:end", 0]
    guides = (("first", 0, "218:280"), ("last", -1, "flf:prepare"))
    if not include_start:
        guides = guides[1:]
    for index, latent, guider, concat, sampled, crop in (
        (1, "218:183", "218:185", "218:199", "219:220", "219:903"),
        (2, "219:192", "219:188", "219:190", "236:223", "flf:crop2"),
    ):
        cond, sample = "181", [latent, 0]
        for role, frame, image in guides:
            node = f"flf:{index}:{role}"
            graph[node] = {"class_type": "LTX25ColabAddGuide" if guide_memory else "LTXVAddGuide", "inputs": {
                "positive": [cond, 0], "negative": [cond, 1], "vae": ["271:256", 0],
                "latent": sample, "image": [image, 0], "frame_idx": frame, "strength": 0.7}}
            cond, sample = node, [node, 2]
        graph[guider]["inputs"].update(positive=[cond, 0], negative=[cond, 1])
        graph[concat]["inputs"]["video_latent"] = sample
        graph[crop] = {"class_type": "LTXVCropGuides", "inputs": {
            "positive": [cond, 0], "negative": [cond, 1], "latent": [sampled, 0]}}
    graph["936"]["inputs"]["samples"] = ["flf:crop2", 2]
    if not include_start:
        for node in ("925", "218:280", "218:222", "219:221"):
            del graph[node]


def build_graph(template, manifest, plan, input_prefix, prompt, seed, output_prefix, tiled=False):
    method = plan.get("method", "8plus3")
    if method not in ("8plus3", "full8"):
        raise ValueError("生成方式が不正です / Invalid generation method")
    guide_memory = plan.get("guide_memory", True)
    if type(guide_memory) is not bool:
        raise ValueError("参照画像のメモリ確保設定が不正です / Invalid reference-image memory setting")
    mode = plan.get("mode", "i2v")
    if mode not in ("i2v", "flf2v", "lf2v", "t2v"):
        raise ValueError("生成モードが不正です / Invalid generation mode")
    audio_mode = plan.get("audio_mode", "file")
    if audio_mode not in ("file", "none"):
        raise ValueError("音源設定が不正です / Invalid audio mode")
    graph = copy.deepcopy(template)
    names = {m["role"]: m["name"] for m in manifest["files"]}
    graph["271:215"] = {"class_type": "UNETLoader", "inputs": {
        "unet_name": names["transformer"], "weight_dtype": "default"}}
    if "projection" in names:
        graph["271:216"] = {"class_type": "DualCLIPLoader", "inputs": {
            "clip_name1": names["text"], "clip_name2": names["projection"], "type": "ltxv"}}
    else:
        graph["271:216"] = {"class_type": "CLIPLoader", "inputs": {
            "clip_name": names["text"], "type": "ltxv", "device": "default"}}
    for node, role in (("271:254", "audio_vae"), ("271:256", "video_vae")):
        graph[node] = {"class_type": "VAELoader", "inputs": {"vae_name": names[role]}}
    graph["271:211"]["inputs"]["model_name"] = names["upscaler"]
    graph["925"]["inputs"]["image"] = input_prefix + "/start.png"
    for node, filename in (("927", "conditioning.wav"), ("297", "scene.wav")):
        graph[node] = {"class_type": "LoadAudio", "inputs": {"audio": input_prefix + "/" + filename}}
    graph["231"]["inputs"]["text"] = prompt
    graph["235"]["inputs"]["noise_seed"] = seed
    graph["219:189"]["inputs"]["noise_seed"] = 0
    graph["218:183"]["inputs"].update(width=plan["width"] // 2, height=plan["height"] // 2,
                                       length=plan["generation_frames"])
    graph["218:246"]["inputs"].update(width=plan["width"], height=plan["height"])
    graph["181"]["inputs"]["frame_rate"] = float(FPS)
    graph["530"]["inputs"].update(batch_index=0, length=plan["frames"])
    if mode in ("flf2v", "lf2v"):
        add_frame_pair(graph, input_prefix + "/end.png", include_start=mode == "flf2v", guide_memory=guide_memory)
    elif mode == "t2v":
        # Same topology as Studio ltx_graph.use_text_input (without optional MSR).
        # Start from empty video latents; keep supplied audio fixed in both passes.
        graph["218:199"]["inputs"]["video_latent"] = ["218:183", 0]
        graph["219:192"]["inputs"]["samples"] = ["219:220", 0]
        graph["219:190"]["inputs"]["video_latent"] = ["219:192", 0]
        graph["219:188"]["inputs"].update(positive=["181", 0], negative=["181", 1])
        for node in ("925", "218:280", "218:222", "219:221", "219:903"):
            del graph[node]
    if tiled:
        graph["936"]["class_type"] = "LTX25ColabTiledDecode"
    del graph["273"]
    graph["create_video"] = {"class_type": "CreateVideo", "inputs": {
        "images": ["530", 0], "fps": float(FPS), "audio": ["297", 0],
        "bit_depth": 8, "color_space": "sRGB", "codec": "none"}}
    if audio_mode == "none":
        # Native AV sampling with no source-audio conditioning. Do not substitute
        # an encoded silent WAV: it would still constrain the model. The audio
        # latent is carried through both passes, but is never decoded or muxed.
        graph["empty_audio"] = {"class_type": "LTXVEmptyLatentAudio", "inputs": {
            "frames_number": plan["generation_frames"], "frame_rate": float(FPS),
            "batch_size": 1, "audio_vae": ["271:254", 0]}}
        graph["218:199"]["inputs"]["audio_latent"] = ["empty_audio", 0]
        for node in ("927", "297", "218:240", "218:245", "218:246"):
            del graph[node]
        del graph["create_video"]["inputs"]["audio"]
    graph["save_video"] = {"class_type": "SaveVideo", "inputs": {
        "video": ["create_video", 0], "filename_prefix": output_prefix, "format": "mp4",
        "format.codec": "h264", "format.codec.encoding": "re-encode", "format.codec.encoding.crf": 19.0}}
    return _direct_graph(graph, plan) if method == "full8" else graph


def _direct_graph(graph, plan):
    if graph['219:220']['inputs']['av_latent'] != ['218:206', 1]:
        raise ValueError('Unexpected first-pass output')
    graph['218:183']['inputs'].update(width=plan['width'], height=plan['height'])
    # FLF and last-frame-only guidance append extra latent frames. Crop them
    # before decoding, just as the upscaler input does in the two-pass graph.
    guided = plan.get('mode', 'i2v') in ('flf2v', 'lf2v')
    graph['936']['inputs']['samples'] = ['219:903', 2] if guided else ['219:220', 0]
    kept = {}

    def visit(key):
        if key in kept:
            return
        node = kept[key] = graph[key]
        for link in node['inputs'].values():
            if isinstance(link, list) and len(link) == 2 and isinstance(link[0], str):
                visit(link[0])

    visit('save_video')
    if '218:206' not in kept or {'219:207', '219:192', '271:211'} & kept.keys():
        raise ValueError('Unexpected full-resolution graph')
    return kept


def output_video(entry, output_root):
    results = entry.get("outputs", {}).get("save_video", {})
    candidates = [item for values in results.values() if isinstance(values, list)
                  for item in values if isinstance(item, dict) and str(item.get("filename", "")).endswith(".mp4")]
    for item in candidates:
        if item.get("type") != "output":
            continue
        path = (Path(output_root) / item.get("subfolder", "") / item["filename"]).resolve()
        if not path.is_relative_to(Path(output_root).resolve()):
            raise RuntimeError("出力パスが不正です / Invalid output path")
        if path.is_file():
            return path
    raise RuntimeError("MP4が保存されていません / No saved MP4 in the completed job")


def atomic_copy(source, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".partial")
    shutil.copyfile(source, temporary)
    temporary.replace(destination)


def safe_name(value, max_bytes=180):
    """Keep readable names while avoiding Windows/Drive path characters."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", str(value)).strip().rstrip(".")
    if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", name, re.I):
        name = "_" + name
    return name.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore").rstrip(" .") or "clip"


def name_time(seconds):
    milliseconds = int(math.floor(seconds * 1000 + 0.5))
    return f"{milliseconds // 1000:03d}_{milliseconds % 1000:03d}"


def automatic_name(source_name, plan):
    """Name the output interval, not the padded generation or requested end."""
    has_audio = plan["audio_mode"] == "file"
    source = source_name if has_audio else (plan.get("source_image") or plan.get("source_end_image") or "clip")
    stem = Path(str(source or "").replace("\\", "/")).stem
    start = plan["start"] if has_audio else 0.0
    end = start + plan["frames"] / plan["fps"]
    interval = f"_{name_time(start)}-{name_time(end)}"
    return safe_name(stem or "clip", max_bytes=180 - len(interval)) + interval
