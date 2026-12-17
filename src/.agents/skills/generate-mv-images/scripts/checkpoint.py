"""Package a resumable checkpoint or verify a complete MV image delivery."""
import argparse
import hashlib
import json
import re
import runpy
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory


STATE = "image-generation-state.json"
PLAN = "mv-video-plan.json"
REQUIRED = (STATE, "mv-production-plan.md", "mv-image-results.md")
MEDIA = (".png", ".jpg", ".jpeg", ".webp")


def verify_final(archive, state):
    """Check the archived plan and images, independently of the ready list."""
    if PLAN not in archive.namelist():
        raise ValueError(f"Final delivery requires {PLAN}")
    if json.loads(archive.read(STATE)) != state:
        raise ValueError("Image state changed during packaging")
    # Only execute the validator shipped with this plugin, never workspace code.
    script = Path(__file__).resolve().parents[2] / "plan-colab-mv/scripts/validate_video_plan.py"
    validate = runpy.run_path(str(script))["validate_plan"]
    plan = validate(zipfile.Path(archive, PLAN))
    if state.get("project_id") != plan["project_id"]:
        raise ValueError("project_id differs between the plan and image state")
    refs = {c["id"]: c["reference_image"] for c in plan["cuts"] if c.get("reference_image")}
    if state.get("video_references", {}) != refs:
        raise ValueError("video_references differs from the planned cut-to-reference mapping")

    from PIL import Image
    assets = {a["id"]: a for a in plan["assets"]}
    checked = set()
    filenames = {}
    for cut in plan["cuts"]:
        for key in ("start_image", "end_image", "reference_image"):
            ident = cut.get(key)
            if not ident or ident in checked:
                continue
            checked.add(ident)
            label = f"{cut['id']}.{key} ({ident})"
            item = state["assets"].get(ident) or {}
            if item.get("status") != "ready":
                raise ValueError(f"{label}: missing or not ready")
            reference = key == "reference_image"
            if reference and item.get("kind") != "reference":
                raise ValueError(f"{label}: expected a reference")
            asset = assets[ident]
            name = asset["filename"]
            directory = "references" if reference else "images"
            selected = item["selected"]
            path = selected["path"]
            if not name or path != f"{directory}/{name}":
                raise ValueError(f"{label}: filename and selected file disagree: {name!r}, {path!r}")
            previous = filenames.setdefault(name.casefold(), (ident, path))
            if previous[1] != path or (reference and previous[0] != ident):
                raise ValueError(f"{label}: conflicting delivery filename {name} with {previous[0]}")
            if not re.fullmatch("[0-9a-f]{64}", selected.get("sha256") or ""):
                raise ValueError(f"{label}: missing SHA-256 for {path}")
            # Hash and ZIP integrity have already been checked. Also reject
            # unreadable images and renamed JPEG/WebP files posing as PNG.
            try:
                with archive.open(path) as stream, Image.open(stream) as image:
                    if image.format != Image.registered_extensions().get(Path(name).suffix.lower()):
                        raise ValueError(f"{label}: actual format {image.format} disagrees with {name}")
                    image.verify()
                with archive.open(path) as stream, Image.open(stream) as image:
                    image.load()
            except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
                raise ValueError(f"{label}: unreadable image {path}") from exc


def checkpoint(folder, *, final=False):
    folder = folder.resolve(strict=True)
    files = {name: folder / name for name in REQUIRED}
    if (folder / PLAN).exists():
        files[PLAN] = folder / PLAN
    for sub in ("references", "images"):
        directory = folder / sub
        if directory.is_symlink() or directory.resolve() != directory:
            raise ValueError(f"Expected workspace directory: {sub}")
        for path in directory.rglob("*"):
            if path.suffix.lower() in MEDIA and path.is_file():
                files[path.relative_to(folder).as_posix()] = path
    for name, path in files.items():
        if path.resolve() != path or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing, linked or empty workspace file: {name}")

    state = json.loads(files[STATE].read_text(encoding="utf-8"))
    if state["format"] != "mv-image-generation-state" or state["version"] != 1:
        raise ValueError("Unsupported image generation state")
    hashes = {}
    assets = state["assets"]
    for asset_id, item in assets.items():
        if item["status"] != "ready":
            continue
        selected = item.get("selected") or {}
        name = selected.get("path")
        if name not in files or not name.startswith(("references/", "images/")):
            raise ValueError(f"{asset_id}: saved image missing from checkpoint: {name}")
        digest = selected.get("sha256")
        if digest and name in hashes and hashes[name] != digest:
            raise ValueError(f"{asset_id}: conflicting hashes for {name}")
        if digest:
            hashes[name] = digest

    # Stage and verify the ZIP before publishing a new link. Earlier links stay valid.
    editions = [int(match[1]) for path in folder.glob("mv-images-*.zip")
                if (match := re.fullmatch(r"mv-images-(?:final-)?(\d+)\.zip", path.name))]
    prefix = "mv-images-final" if final else "mv-images"
    target = folder / f"{prefix}-{max(editions, default=0) + 1:03d}.zip"
    with TemporaryDirectory(dir=folder) as temp:
        staged = Path(temp) / target.name
        with zipfile.ZipFile(staged, "w") as archive:
            for name, path in files.items():
                archive.write(path, name)
        with zipfile.ZipFile(staged) as archive:
            if corrupt := archive.testzip():
                raise ValueError(f"Unreadable ZIP entry: {corrupt}")
            for name, expected in hashes.items():
                digest = hashlib.sha256()
                with archive.open(name) as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                if digest.hexdigest() != expected:
                    raise ValueError(f"Saved image has changed: {name}")
            if final:
                verify_final(archive, state)
        staged.rename(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--final", action="store_true", help="Require a validated plan and all selected images")
    args = parser.parse_args()
    try:
        print(checkpoint(args.folder, final=args.final))
    except (KeyError, TypeError, ValueError, OSError, ImportError, ArithmeticError, RecursionError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Checkpoint failed: {error}\n")
