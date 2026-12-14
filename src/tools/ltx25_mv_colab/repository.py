"""Export the public site and just the sources needed to rebuild this solution."""
from pathlib import Path
import shutil
import zipfile


def copy_site(site, destination):
    destination.mkdir(parents=True, exist_ok=True)
    archive = site.parent / ("MV_Clip_Workflow_" + site.name + ".zip")
    with zipfile.ZipFile(archive) as release:
        for name in release.namelist():
            (destination / name).write_bytes(release.read(name))


def export_repository(destination, site, source, plugin):
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    copy_site(site, destination / "docs")
    inputs = {
        "tools/ltx25_colab": ("build.py", "manifest.json", "prepare.py", "maintenance.py",
            "browser_controller.py", "browser_worker.py", "core.py", "runtime.py", "upload.py",
            "download.py", "metrics.py", "tiled_decode.py", "guide.py", "form.html",
            "upload.js", "download.js"),
        "tools/ltx25_mv_colab": ("build.py", "repository.py", "manual.html", "README_JA_EN.md",
            "repository-readme.md", "contract.py", "mv_runtime.py", "panel.html", "panel.js",
            "mv_preview.py", "preview.html", "preview.js",
            "manifest23.json", "prepare23.py", "drive_models.py", "drive_transfer.py"),
        "tools/ltx_mv_dual": ("build_colab.py", "colab_app.py", "colab_guide.md", "colab.js",
            "dual_engine.py", "dual.js", "default.html", "engine.html"),
        "tools": ("package_mv_clip_workflow.py",),
        "MV_Still_Studio": ("workflow_ltx_i2v.json",),
        "mv_clip_prep": ("index.html", "style.css", "app.js", "contract.js", "files.js", "sequence-preview.js"),
        "browser_editor": ("recent-folder.js",),
        "release/" + plugin.PLUGIN: ("plugin.json", "assets/icon.svg"),
    }
    for name, files in plugin.SKILLS.items():
        inputs[".agents/skills/" + name] = files
    for folder, files in inputs.items():
        for name in files:
            relative = Path(folder) / name
            target = destination / "src" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, target)
    shutil.copyfile(source / "tools/ltx25_mv_colab/repository-readme.md", destination / "README.md")
    notes = source.parent if source.name == "src" else source / "tools/ltx25_mv_colab"
    for name in ("CHANGELOG.md", "TECHNICAL_NOTES.md"):
        shutil.copyfile(notes / name, destination / name)
    shutil.copyfile(site / "LICENSE", destination / "LICENSE")
    (destination / ".gitignore").write_text("/output/\n/.venv/\n__pycache__/\n*.pyc\n", encoding="utf-8")
