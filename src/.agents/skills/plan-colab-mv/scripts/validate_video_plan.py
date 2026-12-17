"""Validate the final saved MV plan. Usage: validate_video_plan.py PATH"""
import argparse
import json
import math
import re
import sys
from decimal import Decimal, DecimalException
from pathlib import Path


SCHEMA = Path(__file__).resolve().parents[1] / "references" / "video-plan.schema.json"
LIMIT = 2 * 1024 * 1024  # MV Clip Prep's JSON input limit.
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
EXTENSIONS = {"image": IMAGE_EXTENSIONS, "reference": IMAGE_EXTENSIONS,
              "audio": (".wav", ".mp3", ".flac", ".m4a", ".ogg")}
RESERVED = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)


def unique_fields(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def number(token):
    value = Decimal(token)
    if not math.isfinite(value):
        raise ValueError(f"non-finite number: {token}")
    return value


def read_plan(path):
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("file exceeds the 2 MiB input limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields,
                      parse_float=number, parse_int=number, parse_constant=number)


def consistency_errors(plan):
    assets = {}
    for index, asset in enumerate(plan["assets"]):
        field = f"assets[{index}] ({asset['id']})"
        if asset["id"] in assets:
            yield f"{field}.id: duplicate asset ID"
        assets[asset["id"]] = asset["kind"]
        for key in ("filename", "filename_hint"):
            name = asset.get(key)
            if name is None:
                continue
            if RESERVED.match(name) or name.endswith((" ", ".")):
                yield f"{field}.{key}: reserved or invalid filename {name!r}"
            if not name.lower().endswith(EXTENSIONS[asset["kind"]]):
                yield f"{field}.{key}: expected a supported {asset['kind']} extension"

    audio = plan["audio_id"]
    if audio is not None and assets.get(audio) != "audio":
        yield f"audio_id: {audio!r} must reference an audio asset"

    cursor = 0
    ids = set()
    references = set()
    seen_insert = False
    main_count = 0
    for index, cut in enumerate(plan["cuts"]):
        field = f"cuts[{index}] ({cut['id']})"
        if cut["id"] in ids:
            yield f"{field}.id: duplicate cut ID"
        ids.add(cut["id"])
        for key in ("start_image", "end_image"):
            ref = cut[key]
            if ref is not None and assets.get(ref) != "image":
                yield f"{field}.{key}: {ref!r} must reference an image asset"
        portrait = cut.get("reference_image")
        if portrait is not None:
            if assets.get(portrait) != "reference":
                yield f"{field}.reference_image: {portrait!r} must reference a person reference asset"
            references.add(portrait)
        if plan["format"] == "mv-video-plan/2" and re.search(r"\bpic1\b", cut["prompt"], re.I):
            yield f"{field}.prompt: leave pic1 to the LTX 2.5 runtime"
        if cut["audio_mode"] == "file" and audio is None:
            yield f"{field}.audio_mode: file requires an audio_id"

        if cut["kind"] == "cutin":
            seen_insert = True
            continue
        main_count += 1
        if seen_insert:
            yield f"{field}.kind: main cuts must precede cut-ins"
        start, end = cut["start"], cut["end"]
        if start != cursor:
            yield f"{field}.start: expected {cursor}, found {start}"
        if end - start != cut["seconds"]:
            yield f"{field}.seconds: expected end - start = {end - start}, found {cut['seconds']}"
        cursor = end
    for asset_id, kind in assets.items():
        if kind == "reference" and asset_id not in references:
            yield f"assets ({asset_id}): unused video reference"
    if not main_count:
        yield "cuts: expected at least one main cut"
    if cursor != plan["song_duration"]:
        yield f"song_duration: last main cut ends at {cursor}, expected {plan['song_duration']}"


def validate_plan(path):
    from jsonschema import Draft202012Validator
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    plan = read_plan(path)
    validator = Draft202012Validator(schema)
    errors = [f"{error.json_path}: {error.message}" for error in validator.iter_errors(plan)]
    if not errors:
        errors = list(consistency_errors(plan))
    if errors:
        raise ValueError("\n".join(errors))
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    path = parser.parse_args().plan
    try:
        plan = validate_plan(path)
    except ImportError:
        print("Validator unavailable: the skill runtime requires jsonschema >= 4.18.", file=sys.stderr)
        return 2
    except (OSError, ValueError, DecimalException, RecursionError) as exc:
        print(f"FAIL {path}: {exc}", file=sys.stderr)
        return 1
    print(f"PASS {path} ({len(plan['cuts'])} cuts, {len(plan['assets'])} assets)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
