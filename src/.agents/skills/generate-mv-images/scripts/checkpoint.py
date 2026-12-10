"""Package one MV image workspace into a numbered, portable checkpoint."""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory


STATE = "image-generation-state.json"
REQUIRED = (STATE, "mv-production-plan.md", "mv-image-results.md")
MEDIA = (".png", ".jpg", ".jpeg", ".webp")


def checkpoint(folder):
    folder = folder.resolve(strict=True)
    files = {name: folder / name for name in REQUIRED}
    if (folder / "mv-video-plan.json").exists():
        files["mv-video-plan.json"] = folder / "mv-video-plan.json"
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
                if (match := re.fullmatch(r"mv-images-(\d+)\.zip", path.name))]
    target = folder / f"mv-images-{max(editions, default=0) + 1:03d}.zip"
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
        staged.rename(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    try:
        print(checkpoint(parser.parse_args().folder))
    except (KeyError, TypeError, ValueError, OSError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Checkpoint failed: {error}\n")
