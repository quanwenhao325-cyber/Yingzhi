"""Build a local release archive from a completed movie and public-facing fields."""

import re
from zipfile import ZipFile


def source_list(project):
    def entry(label, source):
        lines = [
            label + " " + (source.get("title") or "未命名资料"),
            source.get("url") or "本地资料",
            " · ".join(
                source[key] for key in ("via", "artist", "license") if source.get(key)
            ),
        ]
        if (source.get("via") or "").startswith("维基百科"):
            lines.append(
                "Wikipedia 贡献者 · 原文节选及编辑 · CC BY-SA 4.0 "
                "https://creativecommons.org/licenses/by-sa/4.0/"
            )
        return "\n".join(filter(None, lines))

    sources = project.get("sources") or []
    entries = [entry(f"[{i}]", src) for i, src in enumerate(sources, 1)]
    lines = ["讲稿资料", *(entries or ["未提供资料来源，请在发布前核对。"]), "分镜引用与素材"]
    for i, scene in enumerate(project["scenes"], 1):
        refs = " ".join(
            f"[{n}]" for n in scene.get("refs", [])
            if type(n) is int and 1 <= n <= len(sources)
        )
        shot = [f"第 {i} 镜 · {scene['title']}　{refs or '未标注引用'}"]
        if scene.get("credit"):
            shot.append(entry("素材", scene["credit"]))
        elif scene.get("asset"):
            shot.append("本机导入素材，请自行核对授权。")
        for photo in scene.get("photos") or []:
            shot.append(entry("照片", photo))
        lines.append("\n".join(shot))
    return "\n\n".join(lines) + "\n"


def write_package(out, project, library, demos, cover, description):
    movie = project.get("movie")
    if not isinstance(movie, str) or not re.fullmatch(r"hole|flight|[a-f0-9]{32}", movie):
        raise ValueError("请先生成视频，再下载发布包。")
    folder = demos if movie in ("hole", "flight") else library
    video = folder / (movie + ".mp4")
    if video.is_symlink() or not video.is_file():
        raise ValueError("本机未找到成片，请重新生成视频。")
    if not description.strip():
        description = project["scenes"][0]["text"]
    # MP4 and JPEG are already compressed. Never include the full project or local paths.
    with ZipFile(out, "w") as package:
        package.write(video, "视频.mp4")
        package.writestr("封面.jpg", cover)
        package.writestr("标题.txt", project["topic"].strip())
        package.writestr("简介.txt", description.strip())
        package.writestr("来源.txt", source_list(project))
