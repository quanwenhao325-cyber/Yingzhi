"""Single-render queue. Publish only completed outputs and log metadata only."""

import json
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from render import generate

# These fixed labels and numbers are the only progress information logged.
STAGES = {
    "初始化": "请检查项目设置和磁盘空间。",
    "合成配音": "请检查旁白、音色、模型连接或原声素材。",
    "混合配乐": "请检查音乐设置和镜头时长。",
    "绘制动画": "请检查本镜素材、图解和磁盘空间。",
    "合成音轨与字幕": "请检查编码器和磁盘空间。",
    "写入成片": "请检查本地作品目录与可用空间。",
}


class Cancelled(Exception):
    pass


class RenderJobs:
    def __init__(self, folder):
        self.folder = folder
        self.lock = threading.Lock()
        self.jobs = {}
        self.active = None

    def start(self, project):
        with self.lock:
            if self.active:
                raise ValueError("已有任务在渲染，完成后再试。")
            key = uuid.uuid4().hex
            stop = threading.Event()
            self.active = (key, stop)
            self.jobs[key] = dict(progress=0, message="初始化", stage="初始化", scene=1)
            threading.Thread(
                target=self._run, args=(key, stop, project), daemon=True
            ).start()
            return key

    def cancel(self, key):
        with self.lock:
            if self.active and self.active[0] == key:
                self.active[1].set()
                return True
            return False

    def status(self, key):
        with self.lock:
            return self.jobs.get(key, {"error": "任务已过期"})

    def _run(self, key, stop, project):
        def check():
            if stop.is_set():
                raise Cancelled()

        def report(percent, message):
            check()
            stage, _, position = message.partition(" · ")
            if stage not in STAGES:
                stage = "初始化"
            match = re.fullmatch(r"(\d+)/(\d+)", position)
            index = int(match[1]) if match else self.jobs[key]["scene"]
            self.jobs[key] = dict(
                progress=percent, message=message, stage=stage, scene=index
            )

        try:
            check()
            with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
                movie = Path(tmp) / (key + ".mp4")
                cuts = generate(project, movie, report)
                report(99, "写入成片")
                with self.lock:
                    check()
                    for suffix in (".m4a", ".srt", ".mp4"):
                        src = movie.with_suffix(suffix)
                        src.replace(self.folder / src.name)
                    self.jobs[key] = dict(progress=100, message="已生成", cuts=cuts)
                    self.active = None
        except Exception as error:
            with self.lock:
                if not self.active or self.active[0] != key:
                    return
                if stop.is_set():
                    self.jobs[key] = dict(cancelled=True, message="已取消")
                else:
                    state = self.jobs[key]
                    stage, scene = state["stage"], state["scene"]
                    hint = STAGES[stage]
                    record = dict(
                        time=datetime.now(timezone.utc).isoformat(),
                        job=key,
                        scene=scene,
                        stage=stage,
                        reason=hint,
                        category=next(
                            (
                                t.__name__
                                for t in (ValueError, OSError, RuntimeError)
                                if isinstance(error, t)
                            ),
                            "RenderError",
                        ),
                    )
                    # Exceptions may contain secrets, URLs or full request payloads.
                    try:
                        with (self.folder / "render.log").open(
                            "a", encoding="utf-8"
                        ) as f:
                            f.write(json.dumps(record, ensure_ascii=False) + "\n")
                    except OSError:
                        hint += " 本地日志无法写入。"
                    self.jobs[key] = dict(
                        stage=stage,
                        scene=scene,
                        error=f"{stage}失败 · 第 {scene} 镜。{hint}",
                    )
                self.active = None
