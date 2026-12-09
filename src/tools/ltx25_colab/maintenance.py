"""Optional metadata-only diagnostics and explicit Colab Drive write completion."""
from pathlib import Path


def diagnose_sizes(manifest, drive_root):
    for spec in manifest["files"]:
        path = Path(drive_root) / "models" / spec["folder"] / spec["name"]
        actual = path.stat().st_size if path.is_file() else None
        label = "MISSING / 未配置" if actual is None else ("SIZE OK" if actual == spec["bytes"] else "CHECK / サイズ不一致")
        print(f"{label} · {spec['name']} · {actual} / {spec['bytes']} bytes")
        if actual is None:
            print(f"  保存先 / Destination: {path}")
            print("  ファイルがありません。③を実行するか、手動ダウンロードで配置してください。取得後は④を実行します / File missing. Run ③ or download it manually, then run ④.")
        elif actual != spec["bytes"]:
            print(f"  保存先 / Location: {path}")
            print("  このファイルをGoogle Driveから削除して再ダウンロードしてください。削除後に③を再実行するか、手動ダウンロードで配置し直し、④で保存を確定します / Delete this file from Google Drive and download it again. After deleting it, rerun ③ or use manual download, then run ④ to finish saving.")
    print("サイズ情報のみです。モデル本体やハッシュは読みません / File sizes only; no model scan or hashing.")


def finish_drive():
    from google.colab import drive
    print("Driveへの保存を確定しています。完了するまでランタイムを削除しないでください / Finishing Drive writes. Keep the runtime until this finishes.", flush=True)
    try:
        drive.flush_and_unmount()
    except Exception:
        raise RuntimeError("Driveの保存確定に失敗しました。ランタイムを残し、接続・空き容量を確認して④を再実行してください / Could not finish Drive writes. Keep the runtime, check connection and space, then rerun ④.") from None
    print("Driveへの保存確定・接続解除が完了しました。CPUランタイムを削除してGPU版へ進めます / Drive writes finished and Drive disconnected. You can delete the CPU runtime and open the GPU notebook.")
