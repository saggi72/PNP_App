"""Backup and restore of every user data file as one zip with a manifest (no Qt).

Restore is defensive: the manifest must match, member names may not escape the
data folder (zip-slip), checksums are verified, the size is capped, and the
current data is zipped to ``backups/`` before anything is overwritten.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

from pnp_studio import __version__

MANIFEST = "manifest.json"
FORMAT = "mspnp-user-backup"
FORMAT_VERSION = 1
BACKUP_DIR = "backups"
MAX_TOTAL_BYTES = 512 * 1024 * 1024
SKIP_SUFFIXES = (".tmp", ".lock")


class BackupError(ValueError):
    """The archive is not a valid, safe backup of this app."""


@dataclass(frozen=True)
class BackupInfo:
    """Summary of an archive."""

    created: str
    app_version: str
    files: int
    total_bytes: int


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def data_files(data_dir: Path) -> list[Path]:
    """Files to back up: everything except earlier backups and temporary files."""
    result = []
    for path in sorted(data_dir.rglob("*")):
        if not path.is_file() or path.name.endswith(SKIP_SUFFIXES):
            continue
        relative = path.relative_to(data_dir)
        if relative.parts[0] == BACKUP_DIR:
            continue
        result.append(path)
    return result


def create_backup(data_dir: Path, archive: Path, when: datetime | None = None) -> BackupInfo:
    """Zip every data file plus ``manifest.json`` into ``archive``."""
    entries = []
    total = 0
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in data_files(data_dir):
            name = path.relative_to(data_dir).as_posix()
            size = path.stat().st_size
            total += size
            entries.append({"path": name, "size": size, "sha256": _sha256(path)})
            zf.write(path, name)
        created = (when or datetime.now()).isoformat(timespec="seconds")
        manifest = {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "app_version": __version__,
            "created": created,
            "files": entries,
        }
        zf.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
    return BackupInfo(created, __version__, len(entries), total)


def _safe_name(name: str) -> PurePosixPath:
    """Reject absolute paths, drive letters, backslashes and ``..`` (zip-slip)."""
    if not name or "\\" in name or name.startswith("/") or ":" in name:
        raise BackupError(f"Tên tệp không an toàn trong bản sao lưu: {name!r}")
    path = PurePosixPath(name)
    if any(part in ("", ".", "..") for part in path.parts):
        raise BackupError(f"Tên tệp không an toàn trong bản sao lưu: {name!r}")
    if path.parts[0] == BACKUP_DIR:
        raise BackupError(f"Bản sao lưu không được ghi vào thư mục {BACKUP_DIR}: {name!r}")
    return path


def read_manifest(archive: Path) -> tuple[dict[str, object], BackupInfo]:
    """Validate an archive without extracting it."""
    try:
        with zipfile.ZipFile(archive) as zf:
            try:
                manifest = json.loads(zf.read(MANIFEST).decode("utf-8"))
            except KeyError as exc:
                raise BackupError("Thiếu manifest.json: không phải bản sao lưu của app") from exc
            names = {info.filename for info in zf.infolist() if not info.is_dir()} - {MANIFEST}
            sizes = {info.filename: info.file_size for info in zf.infolist()}
    except zipfile.BadZipFile as exc:
        raise BackupError(f"Tệp zip hỏng: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise BackupError("Sai định dạng manifest")
    if int(manifest.get("format_version", 0)) > FORMAT_VERSION:
        raise BackupError("Bản sao lưu từ phiên bản app mới hơn, không khôi phục được")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise BackupError("Manifest thiếu danh sách tệp")
    listed = set()
    total = 0
    for entry in files:
        if not isinstance(entry, dict):
            raise BackupError("Manifest hỏng")
        name = str(entry.get("path", ""))
        _safe_name(name)
        listed.add(name)
        total += int(sizes.get(name, 0))
    if listed != names:
        raise BackupError("Danh sách tệp trong zip không khớp manifest")
    if total > MAX_TOTAL_BYTES:
        raise BackupError("Bản sao lưu quá lớn")
    info = BackupInfo(
        str(manifest.get("created", "")), str(manifest.get("app_version", "")), len(listed), total
    )
    return manifest, info


def restore_backup(archive: Path, data_dir: Path, when: datetime | None = None) -> Path:
    """Restore ``archive`` into ``data_dir``; returns the safety backup of the old data.

    Files of the archive overwrite existing ones; files not in the archive stay.
    Nothing is written when validation or a checksum fails.
    """
    manifest, _info = read_manifest(archive)
    stamp = (when or datetime.now()).strftime("%Y%m%d_%H%M%S")
    safety = data_dir / BACKUP_DIR / f"truoc_khoi_phuc_{stamp}.zip"
    with tempfile.TemporaryDirectory(prefix="pnp_restore_") as tmp:
        staging = Path(tmp)
        with zipfile.ZipFile(archive) as zf:
            entries = manifest["files"]
            if not isinstance(entries, list):
                raise BackupError("Manifest thiếu danh sách tệp")
            for entry in entries:
                relative = _safe_name(str(entry["path"]))
                target = staging.joinpath(*relative.parts)
                if staging.resolve() not in target.resolve().parents:
                    raise BackupError(f"Tên tệp không an toàn: {relative}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(relative.as_posix()) as source, target.open("wb") as out:
                    shutil.copyfileobj(source, out)
                if _sha256(target) != entry.get("sha256"):
                    raise BackupError(f"Sai checksum: {relative}")
        data_dir.mkdir(parents=True, exist_ok=True)
        create_backup(data_dir, safety)
        for path in sorted(staging.rglob("*")):
            if path.is_file():
                destination = data_dir / path.relative_to(staging)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, destination)
    return safety
