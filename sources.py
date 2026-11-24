"""Renewmap project-data refresh.

The authenticated API is the only network data source used by this module.
API keys are read from RENEWMAP_API_KEY or data/renewmap_api_key.txt.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
STATUS_FILE = DATA / "renewmap_source_status.json"
RENEWMAP_JSON = DATA / "renewmap_projects.json"
KEY_FILE = DATA / "renewmap_api_key.txt"
SNAPSHOT_DIR = DATA / "renewmap" / "snapshots"
RUN_LOG_FILE = DATA / "renewmap" / "renewmap_run_log.jsonl"
RENEWMAP_URL = "https://api.renewmap.com.au/api/v1/projects"
USER_AGENT = "renewmap-data-tracker/1.0"
MIN_KEEP_FRACTION = 0.5


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def snapshot_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def file_iso(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).astimezone().isoformat(timespec="seconds")


def _session():
    try:
        import truststore
        truststore.inject_into_ssl()
    except ImportError:
        pass
    import requests
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    return session


def load_status(path: Path = STATUS_FILE) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_status(status: dict, path: Path = STATUS_FILE) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def save_json(payload: dict, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def save_snapshot_response(response, payload: dict, path: Path) -> None:
    """Preserve the response text when available; fall back to the parsed JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    text = getattr(response, "text", None)
    if isinstance(text, str) and text:
        tmp.write_text(text, encoding="utf-8")
    else:
        content = getattr(response, "content", None)
        if isinstance(content, bytes) and content:
            tmp.write_bytes(content)
        else:
            tmp.write_text(
                json.dumps(payload, ensure_ascii=False),
                encoding="utf-8",
            )
    os.replace(tmp, path)


def append_run_log(entry: dict, path: Path = RUN_LOG_FILE) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")


def next_snapshot_path(directory: Path, timestamp: str | None = None) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    timestamp = timestamp or snapshot_timestamp()
    candidate = directory / f"{timestamp}.json"
    suffix = 1
    while candidate.exists():
        candidate = directory / f"{timestamp}_{suffix}.json"
        suffix += 1
    return candidate


def api_key() -> str | None:
    key = os.environ.get("RENEWMAP_API_KEY")
    if key and key.strip():
        return key.strip()
    if KEY_FILE.exists():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
        return key or None
    return None


def content_hash(projects: list) -> str:
    payload = json.dumps(projects, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def refresh_renewmap(status: dict | None = None, *, path: Path = RENEWMAP_JSON,
                     snapshots_dir: Path = SNAPSHOT_DIR, run_log: Path = RUN_LOG_FILE,
                     get=None, key: str | None = None) -> dict:
    """Fetch Renewmap and preserve every successful raw response as a snapshot."""
    status = status or {}
    entry = dict(status.get("renewmap", {}))
    entry["source"] = "Renewmap API"
    path = Path(path)
    attempted_at = now_iso()
    entry["last_attempt"] = attempted_at
    old_count = None
    old_hash = entry.get("hash")

    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            old_projects = payload["projects"]
            old_count = len(old_projects)
            if not old_hash:
                old_hash = content_hash(old_projects)
                entry.setdefault("last_updated", file_iso(path))
        except (OSError, ValueError, KeyError):
            pass

    try:
        key = key or api_key()
        if not key:
            raise RuntimeError("no API key (set RENEWMAP_API_KEY or data/renewmap_api_key.txt)")
        if get is None:
            get = _session().get
        response = get(
            RENEWMAP_URL,
            headers={"Authorization": f"Bearer {key}", "accept": "application/json"},
            params={"limit": 10000, "fields": "all"},
            timeout=180,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
            raise ValueError("response does not contain a projects list")
        projects = payload["projects"]
        if not isinstance(projects, list) or not projects:
            raise ValueError("response has no projects")
        if old_count and len(projects) < old_count * MIN_KEEP_FRACTION:
            raise ValueError(
                f"response has {len(projects)} projects vs {old_count} held; refusing to overwrite"
            )

        current_hash = content_hash(projects)
        snapshot_path = next_snapshot_path(snapshots_dir)
        save_snapshot_response(response, payload, snapshot_path)

        # Keep a convenient latest-payload mirror for callers and the existing status interface.
        save_json(payload, path)
        try:
            from convert import export_data_centres
            export_data_centres(payload)
        except Exception as exc:
            append_run_log({
                "attempt_at": attempted_at,
                "success": False,
                "error": f"CSV export failed: {type(exc).__name__}: {str(exc)[:160]}",
            }, run_log)

        entry["last_checked"] = attempted_at
        entry["last_success"] = attempted_at
        entry["last_updated"] = attempted_at
        entry["last_snapshot"] = str(snapshot_path.relative_to(ROOT)) if snapshot_path.is_relative_to(ROOT) else str(snapshot_path)
        entry["hash"] = current_hash
        entry["project_count"] = len(projects)
        entry["note"] = (
            f"{len(projects):,} projects"
            + (f" (was {old_count:,})" if old_count is not None else "")
        )
        entry.pop("error", None)
        append_run_log({
            "attempt_at": attempted_at,
            "success": True,
            "project_count": len(projects),
            "snapshot": entry["last_snapshot"],
            "content_hash": current_hash,
            "content_changed": current_hash != old_hash,
        }, run_log)
    except Exception as exc:
        entry["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
        append_run_log({
            "attempt_at": attempted_at,
            "success": False,
            "error": entry["error"],
        }, run_log)

    entry.setdefault("last_updated", file_iso(path) if path.exists() else None)
    return entry


def refresh(*, online: bool = True, log=print) -> dict:
    """Refresh Renewmap and update the Renewmap-only status file."""
    status = load_status()
    if online:
        status["renewmap"] = refresh_renewmap(status)
    else:
        status.setdefault("renewmap", {"source": "Renewmap API"})
        status["renewmap"]["last_updated"] = (
            file_iso(RENEWMAP_JSON) if RENEWMAP_JSON.exists() else None
        )
    status["generated"] = now_iso()
    save_status(status)
    entry = status["renewmap"]
    log(
        f"Renewmap: updated {entry.get('last_updated')}, "
        f"checked {entry.get('last_checked', 'NOT CHECKED')}"
        + (f" | {entry['note']}" if entry.get("note") else "")
        + (f" | CHECK FAILED: {entry['error']}" if entry.get("error") else "")
    )
    return status


if __name__ == "__main__":
    refresh()
