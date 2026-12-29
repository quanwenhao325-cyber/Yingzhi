"""Persistent render jobs: disk state, resume after restart, cache pruning.

Job records live in ``.library/jobs/<id>.json`` and include a snapshot of the
project so an interrupted render can continue after the service restarts.
Picture chunks live under ``.library/render-cache/<revision>/`` and are
reused only when the project content hash (revision) is unchanged.
"""

import hashlib, json, os, re, shutil, threading, time
from pathlib import Path

# Fields that do not affect the rendered picture or soundtrack.
_VOLATILE = {
    "id",
    "movie",
    "voiceWarnings",
    "cueReport",
    "saved",
    "cuts",
    "sources",
    "history",
    "quiz",
    "summary",
    "caveat",
    "mode",
    "level",
    "seconds",
}
_ID = re.compile(r"[0-9a-f]{32}\Z")
STATUSES = ("running", "done", "error", "cancelled", "interrupted")


class RenderCancelled(Exception):
    """Raised inside the render pipeline when the user cancels the job."""


def revision(project):
    """Content hash of everything that affects the render output."""
    body = {k: v for k, v in project.items() if k not in _VOLATILE}
    if project.get("mode") == "百科摘录":
        body["attribution"] = [source.get("via", "") for source in project.get("sources", [])]
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def summary(job):
    """Job record without the (potentially large) project snapshot."""
    return {k: v for k, v in job.items() if k != "project"}


class JobStore:
    def __init__(self, root):
        self.root = Path(root)
        self.jobs_dir = self.root / "jobs"
        self.cache_root = self.root / "render-cache"
        self.lock = threading.Lock()

    # -- records ---------------------------------------------------------
    def _path(self, key):
        if not _ID.fullmatch(key or ""):
            return None
        return self.jobs_dir / (key + ".json")

    def save(self, job):
        path = self._path(job.get("id", ""))
        if path is None:
            raise ValueError("任务编号无效。")
        with self.lock:
            self.jobs_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            tmp = self.jobs_dir / (job["id"] + ".tmp")
            tmp.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        return job

    def load(self, key):
        path = self._path(key)
        if path is None or not path.is_file():
            return None
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(job, dict) or job.get("id") != key:
            return None
        if job.get("status") not in STATUSES:
            job["status"] = "interrupted"
        return job

    def list(self, limit=20):
        if not self.jobs_dir.is_dir():
            return []
        jobs = []
        for path in self.jobs_dir.glob("*.json"):
            job = self.load(path.stem)
            if job:
                jobs.append(job)
        jobs.sort(key=lambda j: j.get("created", 0), reverse=True)
        return jobs[:limit]

    def recover(self):
        """Mark jobs left 'running' by a dead process as interrupted.

        Call once at service start, before accepting new renders.
        """
        recovered = []
        for job in self.list(limit=200):
            if job["status"] == "running":
                job["status"] = "interrupted"
                job["message"] = "渲染已中断，可继续渲染"
                job["updated"] = time.time()
                self.save(job)
                recovered.append(job)
        return recovered

    # -- render cache ------------------------------------------------------
    def cache_dir(self, rev):
        if not _ID.fullmatch(rev or ""):
            raise ValueError("项目版本编号无效。")
        folder = self.cache_root / rev
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        return folder

    def prune_cache(self, keep=5, protected=()):
        """Keep the most recently used ``keep`` revision caches.

        Caches referenced by interrupted/cancelled jobs (``protected``)
        are never removed, so a resumable job keeps its finished chunks.
        Returns the revision names removed.
        """
        if not self.cache_root.is_dir():
            return []
        folders = [p for p in self.cache_root.iterdir() if p.is_dir() and _ID.fullmatch(p.name)]
        folders.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        removed = []
        kept = 0
        for folder in folders:
            if folder.name in protected:
                continue
            kept += 1
            if kept > keep:
                shutil.rmtree(folder, ignore_errors=True)
                removed.append(folder.name)
        return removed

    def protected_revisions(self):
        return {
            job["revision"]
            for job in self.list(limit=200)
            if job["status"] in ("interrupted", "cancelled", "running")
            and job.get("revision")
        }
