"""Single-file .yingzhi project packages (ZIP container).

A package carries the project JSON plus every local asset it references
(imported images, video frame folders, downloaded photos, original-voice
recordings) and, optionally, the online narration cache takes for its
scenes. Import validates the manifest and per-file SHA-256 hashes, rejects
path traversal and oversized entries, writes assets back into the library
under fresh ids, and remaps the project references. Nothing in a package
is ever executed.
"""

import copy
import hashlib
import json
import re
import shutil
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from story import check

FORMAT = "yingzhi-project"
VERSION = 1
MAX_PACKAGE = 512 * 1024 * 1024  # compressed upload/download bound
MAX_ENTRIES = 5000
MAX_FILE = 64 * 1024 * 1024  # one asset (imports are capped at 50 MB)
MAX_TOTAL = 1024 * 1024 * 1024  # uncompressed total
MAX_PROJECT = 12 * 1024 * 1024

_ID = re.compile(r"[0-9a-f]{32}")
_ENTRY = re.compile(
    r"(?:manifest\.json|project\.json"
    r"|assets/[0-9a-f]{32}\.(?:jpg|wav|txt)"
    r"|assets/[0-9a-f]{32}/\d{3}\.jpg"
    r"|tts/[0-9a-f]{64}\.zip)"
)


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(512 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def referenced_ids(project):
    """Local asset ids a project needs, grouped by reference kind."""
    refs = {"asset": [], "photo": [], "recording": []}
    for scene in project.get("scenes", []):
        if scene.get("asset"):
            refs["asset"].append(scene["asset"])
        for photo in scene.get("photos") or []:
            # Bundled roll photos (short ids) ship with the app itself.
            if isinstance(photo, dict) and _ID.fullmatch(str(photo.get("id", ""))):
                refs["photo"].append(photo["id"])
        if scene.get("recording"):
            refs["recording"].append(scene["recording"])
    return {kind: list(dict.fromkeys(ids)) for kind, ids in refs.items()}


def _asset_files(kind, asset_id, library):
    """(package path, disk path) pairs for one referenced asset."""
    if not _ID.fullmatch(str(asset_id)):
        raise ValueError("项目里有无效的素材编号，无法打包。")
    if kind == "recording":
        return [
            (f"assets/{asset_id}.wav", library / (asset_id + ".wav")),
            (f"assets/{asset_id}.txt", library / (asset_id + ".txt")),
        ]
    folder = library / asset_id
    if kind == "asset" and folder.is_dir():
        frames = sorted(folder.glob("[0-9][0-9][0-9].jpg"))
        if not frames:
            raise ValueError("有视频素材缺少画面帧，无法打包，请重新导入该素材。")
        return [(f"assets/{asset_id}/{f.name}", f) for f in frames]
    return [(f"assets/{asset_id}.jpg", library / (asset_id + ".jpg"))]


def collect(project, library, include_tts=False, tts_files=()):
    """Resolve every referenced file; fail loudly instead of packing a
    project that would arrive broken on the other machine."""
    library = Path(library)
    entries = []  # dicts: id, kind, path, disk
    seen = set()
    for kind, ids in referenced_ids(project).items():
        for asset_id in ids:
            for path, disk in _asset_files(kind, asset_id, library):
                if path in seen:
                    continue
                seen.add(path)
                if not disk.is_file():
                    raise ValueError(
                        "有引用的本地素材在本机已丢失，无法打包。"
                        "请重新导入或移除该素材后再导出项目包。"
                    )
                entries.append(
                    {"id": asset_id, "kind": kind, "path": path, "disk": disk}
                )
    if include_tts:
        for disk in tts_files:
            disk = Path(disk)
            path = "tts/" + disk.name
            if path not in seen and disk.is_file():
                seen.add(path)
                entries.append(
                    {"id": disk.stem, "kind": "tts", "path": path, "disk": disk}
                )
    return entries


def export_package(project, library, out, include_tts=False, tts_files=(), pronunciation=()):
    """Write a .yingzhi package to path ``out``; return the manifest."""
    project = check(copy.deepcopy(project))
    entries = collect(project, library, include_tts, tts_files)
    total = sum(e["disk"].stat().st_size for e in entries)
    if len(entries) + 2 > MAX_ENTRIES or total > MAX_TOTAL:
        raise ValueError("项目素材太多或太大，无法打成单个项目包。")
    if any(e["disk"].stat().st_size > MAX_FILE for e in entries):
        raise ValueError("有单个素材超过 64 MB，无法打包。")
    for key in ("id", "movie", "cuts"):
        project.pop(key, None)
    project_raw = json.dumps(project, ensure_ascii=False, indent=2).encode()
    if len(project_raw) > MAX_PROJECT:
        raise ValueError("项目数据太大，无法打包。")
    manifest = {
        "format": FORMAT,
        "version": VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "topic": project.get("topic", ""),
        "include_tts": bool(include_tts),
        # Pronunciation dictionary travels in the manifest so the receiving
        # machine narrates with the same readings; older versions ignore it.
        "pronunciation": [
            {
                "word": str(e.get("word", ""))[:12],
                "reading": str(e.get("reading", ""))[:40],
                "pinyin": str(e.get("pinyin", ""))[:40],
            }
            for e in (pronunciation or [])
            if isinstance(e, dict)
        ][:500],
        "project_sha256": hashlib.sha256(project_raw).hexdigest(),
        "assets": [
            {
                "id": e["id"],
                "kind": e["kind"],
                "path": e["path"],
                "size": e["disk"].stat().st_size,
                "sha256": _sha256(e["disk"]),
            }
            for e in entries
        ],
    }
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2)
        )
        archive.writestr("project.json", project_raw)
        for e in entries:
            archive.write(e["disk"], e["path"])
    return manifest


def _validate_names(infos):
    if len(infos) > MAX_ENTRIES:
        raise ValueError("项目包文件数量过多，已拒绝导入。")
    names = []
    total = 0
    for info in infos:
        name = info.filename
        if info.is_dir():
            continue
        parts = name.split("/")
        if (
            "\\" in name
            or name.startswith("/")
            or ":" in parts[0]
            or any(part in ("", ".", "..") for part in parts)
            or not _ENTRY.fullmatch(name)
        ):
            raise ValueError("项目包里有不允许的文件路径，已拒绝导入。")
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise ValueError("项目包里有不允许的链接文件，已拒绝导入。")
        if info.file_size > MAX_FILE and name != "project.json":
            raise ValueError("项目包里有过大的单个文件，已拒绝导入。")
        total += info.file_size
        names.append(name)
    if total > MAX_TOTAL:
        raise ValueError("项目包解压后过大，已拒绝导入。")
    if len(names) != len(set(names)):
        raise ValueError("项目包里有重复文件，已拒绝导入。")
    return names


def _read_json(archive, name, limit):
    info = archive.getinfo(name)
    if info.file_size > limit:
        raise ValueError("项目包数据过大，已拒绝导入。")
    try:
        return json.loads(archive.read(info))
    except (ValueError, UnicodeDecodeError):
        raise ValueError("项目包数据损坏，无法读取。") from None


def import_package(src, library):
    """Validate and unpack a .yingzhi package into ``library``.

    Returns {"project": remapped project, "assets": n, "tts": n}.
    Assets land under fresh ids so importing never overwrites existing
    library files or drafts.
    """
    library = Path(library)
    library.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        archive = zipfile.ZipFile(src)
    except (OSError, zipfile.BadZipFile):
        raise ValueError("这不是有效的 .yingzhi 项目包。") from None
    with archive:
        names = _validate_names(archive.infolist())
        if "manifest.json" not in names or "project.json" not in names:
            raise ValueError("项目包缺少清单或项目数据，已拒绝导入。")
        manifest = _read_json(archive, "manifest.json", MAX_PROJECT)
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
            raise ValueError("这不是映知项目包。")
        version = manifest.get("version")
        if not isinstance(version, int) or version < 1:
            raise ValueError("项目包版本无效，已拒绝导入。")
        if version > VERSION:
            raise ValueError("项目包由更新版本的映知导出，请先升级映知再导入。")
        listed = manifest.get("assets")
        if not isinstance(listed, list):
            raise ValueError("项目包清单损坏，已拒绝导入。")
        by_path = {}
        for entry in listed:
            if (
                not isinstance(entry, dict)
                or entry.get("kind") not in ("asset", "photo", "recording", "tts")
                or not isinstance(entry.get("path"), str)
                or not _ENTRY.fullmatch(entry["path"])
                or entry["path"] in ("manifest.json", "project.json")
                or not isinstance(entry.get("size"), int)
                or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("sha256", "")))
            ):
                raise ValueError("项目包清单损坏，已拒绝导入。")
            by_path[entry["path"]] = entry
        if set(by_path) != set(names) - {"manifest.json", "project.json"}:
            raise ValueError("项目包文件与清单不一致，已拒绝导入。")
        project_raw = archive.read("project.json")
        if len(project_raw) > MAX_PROJECT or hashlib.sha256(
            project_raw
        ).hexdigest() != manifest.get("project_sha256"):
            raise ValueError("项目数据校验失败，文件可能已损坏，已拒绝导入。")
        try:
            project = check(json.loads(project_raw))
        except (ValueError, UnicodeDecodeError):
            raise ValueError("项目包里的项目数据无效，已拒绝导入。") from None
        # Every referenced local asset must be inside the package.
        covered = {(e["kind"], e["id"]) for e in listed}
        for kind, ids in referenced_ids(project).items():
            for asset_id in ids:
                if (kind, asset_id) not in covered:
                    raise ValueError(
                        "项目包缺少项目引用的素材，已拒绝导入，请重新导出。"
                    )
        # Extract to a staging folder, verifying size and hash per file.
        staging = Path(tempfile.mkdtemp(dir=library, prefix=".package-"))
        moved = []
        try:
            for entry in listed:
                target = staging / entry["path"]
                target.parent.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256()
                size = 0
                with archive.open(entry["path"]) as f, target.open("wb") as out:
                    for block in iter(lambda: f.read(512 * 1024), b""):
                        size += len(block)
                        if size > MAX_FILE:
                            raise ValueError("项目包里有过大的单个文件，已拒绝导入。")
                        digest.update(block)
                        out.write(block)
                if size != entry["size"] or digest.hexdigest() != entry["sha256"]:
                    raise ValueError(
                        "素材校验失败，文件可能已损坏或被篡改，已拒绝导入。"
                    )
            # Remap ids and move into place.
            remap = {}
            for entry in listed:
                if entry["kind"] != "tts" and entry["id"] not in remap:
                    remap[entry["id"]] = uuid.uuid4().hex
            tts_count = 0
            for entry in listed:
                staged = staging / entry["path"]
                if entry["kind"] == "tts":
                    dest = library / "tts" / Path(entry["path"]).name
                    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    if not dest.exists():
                        staged.chmod(0o600)
                        staged.replace(dest)
                        moved.append(dest)
                    tts_count += 1
                    continue
                new_id = remap[entry["id"]]
                rel = entry["path"].split("/", 1)[1]  # <id>.jpg / <id>/001.jpg
                dest = library / rel.replace(entry["id"], new_id, 1)
                dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                staged.chmod(0o600)
                staged.replace(dest)
                moved.append(dest)
        except Exception:
            for path in moved:
                path.unlink(missing_ok=True)
            raise
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    for scene in project["scenes"]:
        if scene.get("asset") in remap:
            scene["asset"] = remap[scene["asset"]]
        for photo in scene.get("photos") or []:
            if isinstance(photo, dict) and photo.get("id") in remap:
                photo["id"] = remap[photo["id"]]
        if scene.get("recording") in remap:
            scene["recording"] = remap[scene["recording"]]
    for key in ("id", "movie", "cuts"):
        project.pop(key, None)
    carried = manifest.get("pronunciation")
    return {
        "project": project,
        "assets": sum(1 for e in listed if e["kind"] != "tts"),
        "tts": tts_count,
        "pronunciation": carried if isinstance(carried, list) else [],
    }
